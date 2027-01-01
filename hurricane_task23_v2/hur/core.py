import re, json, math
from pathlib import Path
from datetime import datetime, timedelta
import numpy as np, pandas as pd
from geographiclib.geodesic import Geodesic
from matplotlib.figure import Figure
G = Geodesic.WGS84
COLS = ["Time","Latitude","Longitude","Wind","Pressure","SST"]
COLOR = {"5":"#d81b60","4":"#ff5252","3":"#ff8a30","2":"#ffc02e","1":"#ffee58","TS":"#3ddc84","TD":"#40b4ff","REVIEW":"#b0b0b0"}
RANGE = {"5":">252","4":"209–251","3":"178–208","2":"154–177","1":"119–153","TS":"62–118","TD":"<61","REVIEW":"gap"}

def category(w):
    if w > 252: return "5"
    for c,a,b in (("4",209,251),("3",178,208),("2",154,177),("1",119,153),("TS",62,118)):
        if a <= w <= b: return c
    return "TD" if w < 61 else "REVIEW"

def coord(text, kind):
    s = str(text).strip().upper().replace("−","-")
    n = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", s)]
    h = re.findall(r"[NSEW]", s)
    ok = "NS" if kind=="lat" else "EW"
    if not 1 <= len(n) <= 3 or len(h)>1 or (h and h[0] not in ok) or any(x>=60 for x in n[1:]):
        raise ValueError(f"bad {kind} '{text}'")
    if not h and not re.fullmatch(r"-?\d+(\.\d+)?", s): raise ValueError(f"{kind} '{text}' needs {ok}")
    v = sum(x/60**i for i,x in enumerate(n))
    if s.startswith("-") or (h and h[0] in "SW"): v = -v
    if abs(v) > (90 if kind=="lat" else 180): raise ValueError(f"{kind} out of range")
    return v

def dms(v, kind):
    t = round(abs(v)*3600); d,r = divmod(t,3600); m,s = divmod(r,60)
    return f"{d}° {m:02d}' {s:02d}\" {('N' if v>=0 else 'S') if kind=='lat' else ('E' if v>=0 else 'W')}"

def number(x):
    m = re.fullmatch(r"\s*(-?\d+(?:\.\d+)?)\s*(km/h|kph|mb|hpa|°?\s*c|o\s*c)?\s*", str(x), re.I)
    if not m: raise ValueError(f"bad number '{x}'")
    return float(m[1])

def load(path):
    p = str(path)
    raw = pd.read_csv(p,header=None,dtype=str,encoding_errors="replace",sep=None,engine="python") if p.lower().endswith(".csv") else pd.read_excel(p,header=None,dtype=str)
    rows = raw.fillna("").values.tolist()
    keys = [("time",),("lat",),("lon",),("wind",),("press","mb"),("temp","sst","sea")]
    for i,r in enumerate(rows):
        head = [str(c).lower() for c in r]
        if any("lat" in c for c in head) and any("lon" in c for c in head):
            if i: head = [f"{a} {b}".lower() for a,b in zip(rows[i-1],head)]
            idx = [next((j for j,c in enumerate(head) if any(k in c for k in ks)),None) for ks in keys]
            if None in idx: raise ValueError(f"Missing column(s). Header read: {head}")
            if "mph" in head[idx[3]] or "knot" in head[idx[3]]: raise ValueError("Wind must be km/h")
            return [[r2[j].strip() for j in idx] for r2 in rows[i+1:] if any(str(c).strip() for c in r2)]
    raise ValueError("No header row with Latitude and Longitude")

def process(rows):
    if len(rows)!=8: raise ValueError(f"Exactly 8 observations required, found {len(rows)}")
    out=[]; errors=[]; prev=None
    for i,r in enumerate(rows,1):
        try:
            s = str(r[0]).strip().upper()
            for f in ("%I:%M %p","%H:%M","%H:%M:%S","%I %p","%Y-%m-%d %H:%M:%S","%Y-%m-%d %H:%M"):
                try: t = datetime.strptime(s,f); break
                except ValueError: pass
            else: raise ValueError(f"bad time '{r[0]}'")
            while prev and t<=prev: t += timedelta(days=1)
            if prev and t-prev>timedelta(hours=12): raise ValueError("over 12 h after previous row: check order")
            prev=t
            o = dict(t=t,time=str(r[0]).strip(),lat=coord(r[1],"lat"),lon=coord(r[2],"lon"),wind=number(r[3]),pres=number(r[4]),sst=number(r[5]))
            if not (0<=o["wind"]<=400 and 850<=o["pres"]<=1050 and 0<=o["sst"]<=40): raise ValueError("wind, pressure or SST out of range")
            o["cat"]=category(o["wind"]); out.append(o)
        except ValueError as e: errors.append(f"Row {i}: {e}")
    if errors: raise ValueError("\n".join(errors))
    return out

def motion(a,b):
    g = G.Inverse(a["lat"],a["lon"],b["lat"],b["lon"]); h=(b["t"]-a["t"]).total_seconds()/3600
    return g["azi1"]%360, g["s12"]/1000/h

def predict(obs, n=4):
    w=np.array([1,2,3]); legs=[motion(a,b) for a,b in zip(obs[-4:-1],obs[-3:])]
    v=np.array([s*np.array([math.sin(math.radians(a)),math.cos(math.radians(a))]) for a,s in legs])
    x,y=w@v/6; az=math.degrees(math.atan2(x,y)); speed=math.hypot(x,y)
    step=(obs[-1]["t"]-obs[-2]["t"]); hrs=step.total_seconds()/3600
    turn=np.mean([(b[0]-a[0]+180)%360-180 for a,b in zip(legs,legs[1:])])
    rate={k:w@np.diff([o[k] for o in obs[-4:]])/6 for k in ("wind","pres")}
    last=dict(obs[-1]); out=[]
    for i in range(1,n+1):
        az+=turn*0.5**i
        g=G.Direct(last["lat"],last["lon"],az,speed*hrs*1000)
        cold=max(0,26.5-obs[-1]["sst"])
        wind=max(0,round(last["wind"]+rate["wind"]*0.8**i-2*cold))
        pres=round(min(1015,last["pres"]+rate["pres"]*0.8**i+cold))
        last=dict(t=last["t"]+step,lat=g["lat2"],lon=g["lon2"],wind=wind,pres=pres,cat=category(wind),radius=30*i*hrs/2)
        last["time"]="+%gh %s"%(i*hrs,last["t"].strftime("%I:%M %p")); out.append(last)
    return out

def prompt(obs):
    data="\n".join(f"{o['time']}, {o['lat']:.4f}, {o['lon']:.4f}, {o['wind']:g} km/h, {o['pres']:g} mb, {o['sst']:g} °C" for o in obs)
    return f"""Act as a tropical cyclone analyst. Observations (time, latitude, longitude (decimal degrees, west negative), wind, pressure, sea surface temperature):
{data}
Analyze movement direction and speed, wind and pressure trends, sea surface temperature and intensity.
Then CREATE A GRAPHIC (map image) of the hurricane's movement and predicted path: coastlines, lat/lon grid, north arrow, all 8 observed points (solid line), at least 4 predicted points beyond the last one (dashed line, uncertainty cone), wind speed and category at every point, and this key in km/h: 5 >252; 4 209-251; 3 178-208; 2 154-177; 1 119-153; Tropical Storm 62-118; Tropical Depression <61. Label predictions as AI estimates, not an official forecast. Do not alter the observed data.
Also list the predictions as CSV: Time,Latitude,Longitude,Wind,Pressure"""

def parse_ai(text):
    out=[]
    for line in text.splitlines():
        p=[x.strip() for x in line.strip().strip("|").replace("|",",").split(",")]
        if len(p)!=5 or not re.search(r"\d",p[1]): continue
        wind=number(p[3])
        out.append(dict(time=p[0],lat=coord(p[1],"lat"),lon=coord(p[2],"lon"),wind=wind,pres=number(p[4]),cat=category(wind),radius=0))
    if len(out)<4: raise ValueError(f"Need at least 4 predicted rows, found {len(out)}")
    return out

LAND=json.loads((Path(__file__).parent/"data/land.geojson").read_text(encoding="utf-8"))

def draw(fig, obs, pred=(), source="Local trajectory estimate (not AI)"):
    fig.clear(); fig.set_facecolor("#0b1220"); ax=fig.add_axes([.06,.08,.77,.84]); ax.set_facecolor("#10253f")
    pts=list(obs)+list(pred)
    ref=obs[0]["lon"]; X=lambda v: ref+(v-ref+180)%360-180
    for f in LAND["features"]:
        g=f["geometry"]
        for poly in ([g["coordinates"]] if g["type"]=="Polygon" else g["coordinates"]):
            a=np.array(poly[0]); ax.fill(a[:,0],a[:,1],fc="#35473a",ec="#8fa58f",lw=.7)
    xs=[X(p["lon"]) for p in pts]; ys=[p["lat"] for p in pts]
    cx,cy=(min(xs)+max(xs))/2,(min(ys)+max(ys))/2; k=math.cos(math.radians(cy))
    h=max(max(ys)-min(ys),(max(xs)-min(xs))*k/1.7,3)*.7+1
    ax.set_xlim(cx-h*1.7/k,cx+h*1.7/k); ax.set_ylim(cy-h,cy+h); ax.set_aspect(1/k,adjustable="datalim")
    for name,la,lo in (("Atlantic Ocean",28,-70),("Pacific Ocean",15,-140),("Gulf of Mexico",25,-90),("Caribbean Sea",15,-75),("Florida",28.3,-81.7),("North Carolina",35.5,-79),("Virginia",37.5,-78.5),("Bermuda",32.3,-64.8),("Bahamas",24.5,-76),("Cuba",22,-79),("Hawaii",19.6,-155.5),("Mexico",23,-102),("Japan",36,138),("Philippines",13,122)):
        x0,x1=ax.get_xlim(); y0,y1=ax.get_ylim()
        if x0<X(lo)<x1 and y0<la<y1: ax.text(X(lo),la,name,color="#b8c7d9",style="italic",ha="center",clip_on=True)
    ax.grid(color="white",alpha=.2); ax.tick_params(colors="white")
    ax.xaxis.set_major_formatter(lambda v,_: f"{abs((v+180)%360-180):g}°{'W' if (v+180)%360<180 else 'E'}")
    ax.yaxis.set_major_formatter(lambda v,_: f"{abs(v):g}°{'N' if v>=0 else 'S'}")
    n=len(obs); ax.plot(xs[:n],ys[:n],"-",c="white",lw=2,label="Observed (measured)")
    if pred:
        ax.plot(xs[n-1:],ys[n-1:],"--",c="#00e5ff",lw=2,label="Predicted (estimate)")
        for p,x in zip(pred,xs[n:]):
            if p["radius"]:
                r=p["radius"]/111
                t=np.linspace(0,2*math.pi,60); ax.fill(x+r/k*np.cos(t),p["lat"]+r*np.sin(t),color="#00e5ff",alpha=.1)
    for i,(p,x,y) in enumerate(zip(pts,xs,ys)):
        est=i>=n; side=1 if i%2 else -1
        ax.scatter(x,y,s=110,marker="D" if est else "o",c=COLOR[p["cat"]],ec="#00e5ff" if est else "black",zorder=4)
        ax.annotate(f"{'P'+str(i-n+1) if est else i+1}. {p['time']}\n{p['wind']:g} km/h · {p['cat'] if len(p['cat'])>1 else 'Cat '+p['cat']}",(x,y),
            xytext=(side*55,-side*14),textcoords="offset points",ha="left" if side>0 else "right",va="center",fontsize=8,color="white",zorder=5,
            bbox=dict(fc="#0b1220",ec="#00e5ff" if est else "white",alpha=.85),arrowprops=dict(arrowstyle="-",color="white",alpha=.6))
    first=ax.legend(loc="upper left",bbox_to_anchor=(1.01,1))
    ax.add_artist(first)
    ax.legend(handles=[ax.scatter([],[],c=c,s=80,label=f"{'Cat ' if k_.isdigit() else ''}{k_}  {RANGE[k_]} km/h") for k_,c in COLOR.items()],title="Saffir-Simpson key",loc="upper left",bbox_to_anchor=(1.01,.85))
    ax.annotate("N",xy=(.97,.96),xytext=(.97,.86),xycoords="axes fraction",ha="center",color="white",fontsize=14,arrowprops=dict(arrowstyle="->",color="white",lw=2))
    title="Hurricane Track — Observed"
    if pred: title+=f" + Prediction · {source}"
    ax.set_title(title,color="white",fontsize=13)
    if pred: fig.text(.06,.015,"Predictions are estimates, NOT an official forecast. Shaded circles (local only) are illustrative uncertainty, not statistical confidence.",color="#ffd166",fontsize=8)
    return ax

def table(rows):
    return pd.DataFrame([{"Time":p["time"],"Latitude":dms(p["lat"],"lat"),"Longitude":dms(p["lon"],"lon"),"Wind km/h":p["wind"],"Pressure mb":p["pres"],**({"SST C":p["sst"]} if "sst" in p else {}),"Category":p["cat"]} for p in rows])
