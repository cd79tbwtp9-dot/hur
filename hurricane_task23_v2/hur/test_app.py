import os, tempfile; os.environ["QT_QPA_PLATFORM"]="offscreen"
import pandas as pd, core, main
a=main.QApplication([]); a.setStyleSheet(main.STYLE); d=tempfile.mkdtemp()
def ok(name,c): print(("PASS " if c else "FAIL ")+name); assert c
main.QMessageBox.warning=lambda *x: print("WARNING",x[-1])
w=main.App(); w.resize(1920,1080); w.load("practice.csv")
ok("8 observations",len(w.obs)==8)
ok("DMS conversion",core.dms(core.coord("18o 28' N","lat"),"lat")=="18° 28' 00\" N" and core.coord("153 11 W","lon")<0)
ok("classes and gaps",[core.category(v) for v in (60,61,62,118,119,153,154,177,178,208,209,251,252,253)]==["TD","REVIEW","TS","TS","1","1","2","2","3","3","4","4","REVIEW","5"])
ok("4 predictions",len(w.pred)==4)
ok("12 points labelled",sum("km/h ·" in t.get_text() for t in w.fig.axes[0].texts)==12)
for ext in ("csv","xlsx","xls"):
    if ext!="csv":
        df=pd.read_csv("practice.csv"); p=f"{d}/t.{ext}"
        if ext=="xlsx": df.to_excel(p,index=False)
        else:
            import xlwt; b=xlwt.Workbook(); s=b.add_sheet("a")
            for r,v in enumerate([list(df.columns)]+df.values.tolist()):
                for c,x in enumerate(v): s.write(r,c,x)
            b.save(p)
        ok(ext+" import",len(core.process(core.load(p)))==8)
for fn,name in ((w.exp_map,"m.png"),(w.exp_map,"m.pdf"),(w.exp_pdf,"s.pdf"),(lambda:w.exp_csv(w.obs,""),"o.csv"),(lambda:w.exp_csv(w.pred,""),"p.csv")):
    main.save=lambda *x,n=name:f"{d}/{n}"; fn(); ok("export "+name,os.path.getsize(f"{d}/{name}")>100)
w.answer.setPlainText("Time,Latitude,Longitude,Wind,Pressure\n"+"\n".join(f"+{i*2}h,{34+i*.2},{-74+i*.5},120,992" for i in range(1,5))); w.use_ai(); ok("pasted AI points",len(w.pred)==4)
w.cal=[(x,y,20-y/100,-155+x/100) for x in (0,100,200) for y in (0,100)]; r,err,inside=w.solve(50,50)
ok("eye calibration (synthetic)",abs(r[0][0]-19.5)<1e-6 and abs(r[0][1]+154.5)<1e-6 and inside)
ok("window min fits 1920x1080",w.minimumSizeHint().width()<=1920 and w.minimumSizeHint().height()<=1040)
w.use_local(); w.figure().savefig("/tmp/map.png",dpi=70)
for o in w.local: print(o["time"],core.dms(o["lat"],"lat"),core.dms(o["lon"],"lon"),o["wind"],o["pres"],o["cat"])
