"""Builds synthetic-50.json: invented prescriptions with exact answers, for the Batch page's "Restore backup".
Run: python make_synthetic.py [folder with unpacked @fontsource/kalam]   (needs playwright + chromium)
"""
import base64, json, pathlib, random, sys
from playwright.sync_api import sync_playwright

here = pathlib.Path(__file__).parent
rng = random.Random(2027)
fonts = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/fonts")

# (form, name, strength). About half are NOT in the app's drug list, so method 3 is not handed every answer.
DRUGS = [("Tab", "Dolo", "650 mg"), ("Tab", "Paracetamol", "500 mg"), ("Cap", "Amoxicillin", "500 mg"), ("Tab", "Azithral", "500 mg"),
         ("Tab", "Pan", "40 mg"), ("Cap", "Omez", "20 mg"), ("Tab", "Cetzine", "10 mg"), ("Tab", "Montair", "10 mg"), ("Tab", "Brufen", "400 mg"),
         ("Tab", "Glycomet", "500 mg"), ("Tab", "Amlong", "5 mg"), ("Tab", "Telma", "40 mg"), ("Tab", "Atorva", "10 mg"),
         ("Tab", "Cefixime", "200 mg"), ("Cap", "Doxycycline", "100 mg"), ("Tab", "Ofloxacin", "200 mg"), ("Tab", "Rabeprazole", "20 mg"),
         ("Tab", "Hydroxyzine", "25 mg"), ("Tab", "Prednisolone", "10 mg"), ("Tab", "Sertraline", "50 mg"), ("Tab", "Glimepiride", "2 mg"),
         ("Tab", "Atenolol", "50 mg"), ("Tab", "Furosemide", "40 mg"), ("Tab", "Loratadine", "10 mg"), ("Tab", "Levofloxacin", "500 mg"),
         ("Tab", "Clopidogrel", "75 mg"), ("Tab", "Folic acid", "5 mg"), ("Cap", "Itraconazole", "100 mg")]
FREQ = ["1-0-1", "1-1-1", "0-0-1", "1-0-0", "1+0+1", "OD", "BD", "TDS", "HS", "SOS"]
NOTES = ["after food", "before food", "खाने के बाद", "खाने से पहले", "with water", ""]
DIAG = ["fever", "cough and cold", "acidity", "follow up", "body pain", "allergy", "routine review"]


def case(i):
    meds, lines = [], []
    for n, (form, name, strength) in enumerate(rng.sample(DRUGS, rng.randint(2, 5)), 1):
        freq, note = rng.choice(FREQ), rng.choice(NOTES)
        qty = f"1 {'cap' if form == 'Cap' else 'tab'}" if freq in ("HS", "SOS", "OD", "BD", "TDS") and rng.random() < .5 else ""
        dur = f"x {rng.choice([3, 5, 7, 10, 15])} days" if freq != "SOS" else ""
        meds.append({"name": name, "strength": strength, "dose_qty": qty, "frequency_raw": freq, "duration_raw": dur})
        lines.append("   ".join(x for x in (f"{n}. {form} {name} {strength}", qty, freq, dur, note) if x))
    head = [f"Dr. Test Doctor {chr(65 + i % 26)}, MBBS", f"Patient: Sample {i + 1:02d}   Age: {rng.randint(19, 75)}",
            f"C/o: {rng.choice(DIAG)}", "Rx"]
    return meds, head + lines


def page_html(lines, script, i):
    face = ""
    for subset in ("latin", "devanagari"):
        data = base64.b64encode(next(fonts.rglob(f"kalam-{subset}-400-normal.woff2")).read_bytes()).decode()
        face += f"@font-face{{font-family:Hand;src:url(data:font/woff2;base64,{data})}}" if subset == "latin" else \
                f"@font-face{{font-family:HandDeva;src:url(data:font/woff2;base64,{data})}}"
    font = "Hand,HandDeva" if script else "Arial,HandDeva"
    tilt = rng.uniform(-1.8, 1.8)
    ink = rng.choice(["#111", "#1a2a6c", "#222"])
    body = "".join(f"<div style='margin:{rng.randint(8, 16)}px 0 0 {rng.randint(0, 14)}px;white-space:pre-wrap'>{x}</div>" for x in lines)
    return (f"<style>{face}body{{margin:0;width:900px;height:640px;background:{rng.choice(['#fff', '#fbf8ef', '#f4f4f0'])};overflow:hidden}}</style>"
            f"<div style='padding:26px 40px;transform:rotate({tilt}deg);font:{rng.randint(22, 25)}px {font};color:{ink}'>"
            f"<div style='color:#c00;font:18px Arial'>SYNTHETIC TEST DATA - NOT A REAL PRESCRIPTION</div>{body}</div>")


out = []
with sync_playwright() as p:
    page = p.chromium.launch().new_page(viewport={"width": 900, "height": 640})
    for i in range(50):
        script = i % 2 == 1
        meds, lines = case(i)
        page.set_content(page_html(lines, script, i))
        page.evaluate("document.fonts.ready")
        jpg = page.screenshot(type="jpeg", quality=rng.randint(55, 80))
        out.append({"id": f"synthetic-{i + 1:02d}", "label": f"case{501 + i}", "set": "synthetic",
                    "type": "handwriting-font" if script else "printed", "image": "data:image/jpeg;base64," + base64.b64encode(jpg).decode(),
                    "truth": "\n".join(lines), "raw": "", "corrected": "", "gold": meds, "checked": False, "hidden_ok": True})
(here / "synthetic-50.json").write_text(json.dumps(out, ensure_ascii=False), "utf-8")
print(len(out), "cases")
