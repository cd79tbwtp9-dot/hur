# Hurricane Analysis, MATE ROV 2027 Task 2.3
## Install and run
Python 3.10+. Windows: double-click run.bat (internet needed the first time only).
Other: `pip install -r requirements.txt` then `python main.py`. After installation it runs offline.

## On the day
1. Tab 1: open the judge's map image (scan or screenshot it). Calibrate 6 grid intersections around the eye, mark the eye, then Verify. One attempt: the lock lasts only while the app is open.
2. Tab 2: import the .csv or .xls. Check the rows against the printed sheet.
3. Tab 3: show the judge the track (8 points, wind speeds, key).
4. Tab 6: copy the prompt into an AI that draws images, then load its graphic and show it. Check its points against the data. F5 presents the app's own map.

The manual awards Stage 3 for a graphic generated in AI from your prompt. The local estimate is a backup and may not earn those points. Ask your regional coordinator whether internet/AI access is available at the station.

Local method: weighted velocity of the last 3 legs with damped turning; damped wind/pressure trends; weakening when SST is below 26.5 °C. Uncertainty circles are illustrative.
Land: Natural Earth 1:50m (public domain). practice.csv is the manual's sample data.

## Testing report
`test_app.py` (needs `pip install xlwt`) ran on Linux, offscreen: all checks passed; output in test_output.txt.
NOT tested: Windows/run.bat, a real 1920×1080 screen, mouse zoom/pan/clicking, eye accuracy on a real map (only synthetic maths), and any external AI.
