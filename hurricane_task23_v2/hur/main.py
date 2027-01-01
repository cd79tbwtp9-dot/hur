import sys
import numpy as np
from PySide6.QtWidgets import *
from PySide6.QtGui import QPixmap, QPen, QColor, QPainter, QIcon, QShortcut, QKeySequence
from PySide6.QtCore import Qt
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg, NavigationToolbar2QT
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.figure import Figure
import core

class ImageView(QGraphicsView):
    def __init__(self, click=None):
        super().__init__(); self.setScene(QGraphicsScene()); self.click=click
        self.setDragMode(QGraphicsView.ScrollHandDrag); self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
    def open(self, path):
        pm=QPixmap(path)
        if pm.isNull(): raise ValueError("Cannot read image (use PNG/JPG)")
        self.scene().clear(); self.resetTransform(); self.scene().addPixmap(pm); self.setSceneRect(pm.rect())
        self.fitInView(pm.rect(),Qt.KeepAspectRatio)
    def wheelEvent(self,e):
        f=1.25 if e.angleDelta().y()>0 else .8; self.scale(f,f)
    def mouseDoubleClickEvent(self,e):
        if self.click:
            p=self.mapToScene(e.position().toPoint())
            if self.sceneRect().contains(p): self.click(p.x(),p.y())
    def mark(self,x,y,color):
        pen=QPen(QColor(color),2); pen.setCosmetic(True)
        self.scene().addLine(x-8,y,x+8,y,pen); self.scene().addLine(x,y-8,x,y+8,pen)

def white_icons(bar):
    for a in bar.actions():
        if not a.icon().isNull():
            pm=a.icon().pixmap(48,48); p=QPainter(pm); p.setCompositionMode(QPainter.CompositionMode_SourceIn)
            p.fillRect(pm.rect(),QColor("white")); p.end(); a.setIcon(QIcon(pm))
    return bar

def row(*items):
    w=QWidget(); l=QHBoxLayout(w); l.setContentsMargins(0,0,0,0)
    for i in items: l.addWidget(i)
    return w
def button(text,fn):
    b=QPushButton(text); b.clicked.connect(lambda: guard(fn)); return b
def guard(fn):
    try: fn()
    except Exception as e: QMessageBox.warning(None,"Check input",str(e))
def page(*items, stretch=None):
    w=QWidget(); l=QVBoxLayout(w)
    for i in items: l.addWidget(i, 1 if i is stretch else 0)
    return w
def fill(t,df):
    t.setRowCount(len(df)); t.setColumnCount(len(df.columns)); t.setHorizontalHeaderLabels(list(df.columns))
    for r,vals in enumerate(df.fillna("").astype(str).values):
        for c,v in enumerate(vals): t.setItem(r,c,QTableWidgetItem(v))
    t.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
def save(name,filt):
    return QFileDialog.getSaveFileName(None,"Export",name,filt)[0]

class App(QMainWindow):
    def __init__(self):
        super().__init__(); self.setWindowTitle("Hurricane Analysis — MATE ROV 2027 Task 2.3")
        self.obs=[]; self.pred=[]; self.local=[]; self.source=""; self.cal=[]; self.eye=None; self.reported=False
        self.tabs=QTabWidget(); self.setCentralWidget(self.tabs); add=self.tabs.addTab
        # 1 eye
        self.view=ImageView(self.clicked); self.mode=QComboBox(); self.mode.addItems(["Calibrate grid point","Mark eye"])
        self.glat=QLineEdit(placeholderText="Grid latitude e.g. 19 N"); self.glon=QLineEdit(placeholderText="Grid longitude e.g. 154 W")
        self.eyeinfo=QLabel("Open the map. Double-click at least 4 grid intersections around the eye (6 gives an error check), then mark the eye. Wheel = zoom, drag = pan.")
        self.eyeinfo.setWordWrap(True)
        add(page(row(button("Open map image",self.open_map),self.mode,self.glat,self.glon,button("Reset calibration",self.open_reset),button("Verify && report",self.verify)),self.eyeinfo,self.view,stretch=self.view),"1 Eye Identification")
        # 2 import
        self.edit=QTableWidget(8,6); self.edit.setHorizontalHeaderLabels(core.COLS); self.edit.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        add(page(row(button("Import CSV / XLS / XLSX",self.imp),button("Validate && plot table",self.apply)),QLabel("Or type the 8 rows from the judge's sheet (e.g. 30 13 N, 76 35 W), then Validate."),self.edit,stretch=self.edit),"2 Data Import")
        # 3 map, 4 table, 5 intensity
        self.fig=Figure(); self.canvas=FigureCanvasQTAgg(self.fig)
        add(page(row(white_icons(NavigationToolbar2QT(self.canvas,self)),button("Export PNG/PDF",self.exp_map),button("Presentation (F5)",self.present)),self.canvas,stretch=self.canvas),"3 Tracking Map")
        self.table=QTableWidget(); add(page(self.table,button("Export observations CSV",lambda:self.exp_csv(self.obs,"observations.csv")),stretch=self.table),"4 Observations")
        self.fig2=Figure(); self.c2=FigureCanvasQTAgg(self.fig2); self.intinfo=QLabel()
        add(page(self.intinfo,self.c2,stretch=self.c2),"5 Intensity")
        # 6 AI
        self.ptext=QPlainTextEdit(); self.answer=QPlainTextEdit(placeholderText="Paste the AI's CSV rows: Time,Latitude,Longitude,Wind,Pressure")
        self.ptable=QTableWidget(); self.aiview=ImageView()
        left=page(QLabel("Prompt (paste into an AI that can draw images)"),self.ptext,button("Copy prompt",lambda:QApplication.clipboard().setText(self.ptext.toPlainText())),self.answer,
            row(button("Use pasted AI points",self.use_ai),button("Use local estimate",self.use_local)),self.ptable,
            row(button("Export predictions CSV",lambda:self.exp_csv(self.pred,"predictions.csv")),button("Export summary PDF",self.exp_pdf)))
        right=page(button("Load the AI-generated graphic (show this to the judge)",self.load_ai),self.aiview,stretch=self.aiview)
        sp=QSplitter(); sp.addWidget(left); sp.addWidget(right); sp.setSizes([900,900]); add(sp,"6 AI Prediction")
        # 7 presentation
        self.fig3=Figure(); self.c3=FigureCanvasQTAgg(self.fig3); self.t3=QTableWidget(); self.t3.setMaximumHeight(260)
        add(page(self.c3,self.t3,stretch=self.c3),"7 Final Presentation")
        QShortcut(QKeySequence("F5"),self,self.present); QShortcut(QKeySequence("F11"),self,self.full)
        QShortcut(QKeySequence("Escape"),self,self.leave)

    def open_map(self):
        p=QFileDialog.getOpenFileName(self,"Map","","Images (*.png *.jpg *.jpeg *.bmp *.tif)")[0]
        if p: self.path=p; self.open_reset()
    def open_reset(self):
        if not getattr(self,"path",None): return
        self.view.open(self.path); self.cal=[]; self.eye=None; self.eyeinfo.setText("Calibrate at least 4 grid intersections, then mark the eye.")
    def solve(self,x,y):
        P=np.array([[c[0],c[1]] for c in self.cal]); m=P.mean(0); s=P.std(0)+1e-9
        def basis(q):
            u,v=((q-m)/s).T; return np.c_[np.ones_like(u),u,v,u*v]
        A=basis(P); B=np.array([c[2:] for c in self.cal])
        if len(self.cal)<4 or np.linalg.matrix_rank(A)<4: raise ValueError("Need 4+ intersections spread over two latitudes and two longitudes")
        k=np.linalg.lstsq(A,B,rcond=None)[0]
        err=np.abs(A@k-B).max()*60 if len(self.cal)>4 else None
        inside=all(P.min(0)<=(x,y)) and all((x,y)<=P.max(0))
        return basis(np.array([[x,y]]))@k, err, inside
    def clicked(self,x,y):
        def go():
            if self.mode.currentIndex()==0:
                self.cal.append((x,y,core.coord(self.glat.text(),"lat"),core.coord(self.glon.text(),"lon")))
                self.view.mark(x,y,"yellow"); self.eye=None; self.eyeinfo.setText(f"{len(self.cal)} calibration points")
            else:
                r,err,inside=self.solve(x,y); lat,lon=r[0]; self.view.mark(x,y,"red")
                self.eye=(lat,lon,err,inside)
                self.eyeinfo.setText(f"Candidate eye: {core.dms(lat,'lat')}, {core.dms(lon,'lon')}  |  "
                    +(f"grid fit error {err:.1f}′ (click precision not included)" if err is not None else "no error check: add 2 more grid points")
                    +("" if inside else "  |  WARNING: eye is outside the calibrated area"))
        guard(go)
    def verify(self):
        if not self.eye: raise ValueError("Calibrate and mark the eye first")
        lat,lon,err,inside=self.eye
        text=f"Latitude:  {core.dms(lat,'lat')}\nLongitude: {core.dms(lon,'lon')}"
        if self.reported: QMessageBox.information(self,"Already reported",self.reported); return
        warn="" if inside and err is not None and err<=2 else "\n\nWARNING: accuracy not checked or doubtful."
        if QMessageBox.question(self,"Verify (ONE attempt)",text+warn+"\n\nHave you checked every grid value? Lock and report?")==QMessageBox.Yes:
            self.reported=text; QMessageBox.information(self,"Read to judge",text)
    def imp(self):
        p=QFileDialog.getOpenFileName(self,"Data","","Data (*.csv *.xls *.xlsx)")[0]
        if p: self.load(p)
    def load(self,p):
        rows=core.load(p); self.edit.setRowCount(len(rows))
        for r,vals in enumerate(rows):
            for c,v in enumerate(vals): self.edit.setItem(r,c,QTableWidgetItem(v))
        self.obs=[]; self.apply()
    def apply(self):
        self.obs=[]; self.pred=[]
        for f in (self.fig,self.fig2,self.fig3): f.clear(); f.canvas.draw_idle()
        for t in (self.table,self.ptable,self.t3): t.setRowCount(0)
        rows=[[self.edit.item(r,c).text() if self.edit.item(r,c) else "" for c in range(6)] for r in range(self.edit.rowCount())]
        self.obs=core.process(rows); self.local=core.predict(self.obs); self.ptext.setPlainText(core.prompt(self.obs)); self.answer.clear()
        fill(self.table,core.table(self.obs)); self.fig2.clear()
        for i,(k,l) in enumerate((("wind","Wind km/h"),("pres","Pressure mb"),("sst","SST °C")),1):
            a=self.fig2.add_subplot(3,1,i); a.plot([o["time"] for o in self.obs],[o[k] for o in self.obs],"o-"); a.set_ylabel(l); a.grid(alpha=.3)
        self.c2.draw_idle()
        az,sp=core.motion(self.obs[-2],self.obs[-1]); d={k:self.obs[-1][k]-self.obs[0][k] for k in ("wind","pres")}
        review=[o["time"] for o in self.obs if o["cat"]=="REVIEW"]
        self.intinfo.setText(f"Latest heading {az:.0f}°, speed {sp:.0f} km/h, category {self.obs[-1]['cat']}. Change since first: wind {d['wind']:+g} km/h, pressure {d['pres']:+g} mb."+(f"  REVIEW category gap: {review}" if review else ""))
        self.use_local(); self.tabs.setCurrentIndex(2)
    def show_pred(self,pred,source):
        self.pred=pred; self.source=source
        for f in (self.fig,self.fig3): core.draw(f,self.obs,pred,source); f.canvas.draw_idle()
        fill(self.ptable,core.table(pred)); fill(self.t3,core.table(self.obs+pred).assign(Type=["Measured"]*8+["Estimate"]*len(pred)))
    def need(self):
        if not self.obs: raise ValueError("Import 8 observations first")
    def use_local(self): self.need(); self.show_pred(self.local,"Local trajectory estimate (not AI)")
    def use_ai(self): self.need(); self.show_pred(core.parse_ai(self.answer.toPlainText()),"External AI points (pasted by operator)")
    def load_ai(self):
        p=QFileDialog.getOpenFileName(self,"AI graphic","","Images (*.png *.jpg *.jpeg *.webp)")[0]
        if p: self.aiview.open(p)
    def exp_map(self):
        self.need(); p=save("track.png","PNG (*.png);;PDF (*.pdf)")
        if p: self.figure().savefig(p,dpi=160)
    def figure(self):
        f=Figure(figsize=(16,9)); core.draw(f,self.obs,self.pred,self.source); return f
    def exp_csv(self,rows,name):
        self.need(); p=save(name,"CSV (*.csv)")
        if p:
            df=core.table(rows).assign(LatDecimal=[r["lat"] for r in rows],LonDecimal=[r["lon"] for r in rows])
            if rows is self.pred: df["Source"]=self.source
            df.to_csv(p,index=False,encoding="utf-8-sig")
    def exp_pdf(self):
        self.need(); p=save("prediction_summary.pdf","PDF (*.pdf)")
        if not p: return
        with PdfPages(p) as pdf:
            pdf.savefig(self.figure())
            f=Figure(figsize=(16,9)); a=f.subplots(); a.axis("off"); df=core.table(self.pred)
            a.set_title(f"{self.source} — estimates, not an official forecast")
            a.table(cellText=df.fillna("").astype(str).values,colLabels=df.columns,loc="center").scale(1,2); pdf.savefig(f)
    def present(self):
        guard(self.need)
        if self.obs: self.tabs.setCurrentIndex(6); self.tabs.tabBar().hide(); self.showFullScreen()
    def full(self): self.showNormal() if self.isFullScreen() else self.showFullScreen()
    def leave(self): self.tabs.tabBar().show(); self.showMaximized()

STYLE="QWidget{background:#0b1220;color:#e6f1ff;font-size:14px}QPushButton{background:#17406b;padding:8px 14px;border-radius:4px}QLineEdit,QPlainTextEdit,QTableWidget,QComboBox{background:#111c30}QHeaderView::section,QTabBar::tab{background:#152642;padding:8px}QTabBar::tab:selected{background:#1f5c99}QToolBar{background:#0b1220;border:0}"
if __name__=="__main__":
    a=QApplication(sys.argv); a.setStyleSheet(STYLE); w=App(); w.showMaximized(); sys.exit(a.exec())
