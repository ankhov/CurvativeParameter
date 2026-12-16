"""Portable, offline exports for a saved experiment."""
import io
import json
import re
from datetime import datetime
from pathlib import Path
from xml.sax.saxutils import escape
from zipfile import ZIP_DEFLATED, ZipFile

from django.http import HttpResponse
from PIL import Image, ImageDraw, ImageFont

STOP_REASONS = {
    "cooling_complete": ('Охлаждение завершено. Глобальный минимум не гарантирован.', 'Cooling complete. A global minimum is not guaranteed.'),
    "no_improvement": ('Шаг по обеим координатам не уменьшает ошибку.', 'Neither coordinate step reduces the error.'),
    "gradient_tolerance": ('Норма градиента достигла заданного допуска.', 'Gradient norm reached the specified tolerance.'),
    "step_tolerance": ('Оба шага меньше заданного порога.', 'Both step sizes fell below the threshold.'),
    "iteration_limit": ('Достигнут лимит итераций', 'Iteration limit reached'),
    "stagnation": ('Шаг перестал изменять параметры. Критерий остановки не выполнен.', 'The step no longer changes the parameters. The stopping criterion was not met.'),
    "unknown": ('Причина остановки не сохранена.', 'Stopping reason unavailable.'),
}

DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
NS = "http://schemas.openxmlformats.org"


DRAWING = f"""<w:p><w:r><w:drawing>
<wp:inline xmlns:wp="{NS}/drawingml/2006/wordprocessingDrawing"
 xmlns:a="{NS}/drawingml/2006/main" xmlns:pic="{NS}/drawingml/2006/picture"
 xmlns:r="{NS}/officeDocument/2006/relationships">
 <wp:extent cx="6000000" cy="2625000"/><wp:docPr id="1" name="Margules model"/>
 <a:graphic><a:graphicData uri="{NS}/drawingml/2006/picture"><pic:pic>
 <pic:nvPicPr><pic:cNvPr id="1" name="fit.png"/><pic:cNvPicPr/></pic:nvPicPr>
 <pic:blipFill><a:blip r:embed="fit"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill>
 <pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="6000000" cy="2625000"/></a:xfrm>
 <a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr>
 </pic:pic></a:graphicData></a:graphic>
</wp:inline></w:drawing></w:r></w:p>"""

METHOD_NAMES = {
    "gauss": "Coordinate descent", "gauss_step": "Adaptive coordinate descent",
    "gradient": "Gradient descent", "gradient_step": "Adaptive gradient descent",
    "annealing": "Simulated annealing",
}
COLORS = ["205FC8", "A3480A", "007B59", "773EB9", "B52464"]


def plot_png(runs, points, pressure):
    image = Image.new("RGB", (1440, 630), "white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default(size=27)
    ink = "#22262B"
    ys = [r["gexp"] for r in points] + [y for r in runs for y in r["curve"]["y"]]
    margin = (max(ys) - min(ys)) * .06 or 1
    low, high = min(ys) - margin, max(ys) + margin

    def xy(x, y):
        return (205 + 1190*x, 540 - 470*(y-low)/(high-low))

    draw.text((205, 5), "P (kPa)" if pressure else "G^E (J/mol)", fill=ink, font=font)
    for i in range(6):
        value = low + (high-low)*i/5
        x, y = xy(i/5, value)
        draw.line([(205, y), (1395, y)], fill="#DADDE1", width=2)
        draw.text((189, y), f"{value:.5g}", font=font, fill=ink, anchor="rm")
        draw.text((x, 562), f"{i/5:g}", font=font, fill=ink, anchor="mt")
    draw.text((800, 595), "x2", font=font, fill=ink, anchor="mt")
    for i, run in enumerate(runs):
        curve = run["curve"]
        draw.line([xy(x, y) for x, y in zip(curve["x"], curve["y"])],
                  fill="#" + COLORS[i], width=5, joint="curve")
    for point in points:
        draw.circle(xy(point["x2"], point["gexp"]), 9, fill=ink, outline="white", width=2)
    output = io.BytesIO()
    image.save(output, "PNG")
    return output.getvalue()


def report_docx(payload, runs, lang, *, chart=True, measurements=True, compact=False, digits=7):
    ds = payload["dataset"]
    pressure = bool(ds.get("saturation"))
    points = [r for r in runs[0]["rows"] if not r.get("boundary")]
    paragraphs = []

    def tr(ru, en):
        return en if lang == "en" else ru

    unit = tr("кПа", "kPa") if pressure else tr("Дж/моль", "J/mol")

    def paragraph(text, size=21, bold=False, color="20232A"):
        safe = escape(re.sub(r"[\x00-\x08\x0b-\x1f]", "", str(text)))
        weight = "<w:b/>" if bold else ""
        spacing = 15 if compact else 45
        if compact:
            size = max(17, size - 2)
        paragraphs.append(f'<w:p><w:pPr><w:spacing w:before="{spacing}" w:after="{spacing}"/></w:pPr>'
                          f'<w:r><w:rPr>{weight}<w:color w:val="{color}"/><w:sz w:val="{size}"/></w:rPr>'
                          f'<w:t>{safe}</w:t></w:r></w:p>')

    def table(headers, rows, widths, colored=False):
        paragraphs.append('<w:tbl><w:tblPr><w:tblW w:w="9600" w:type="dxa"/>'
                          '<w:tblLayout w:type="fixed"/></w:tblPr><w:tblGrid>')
        paragraphs.extend(f'<w:gridCol w:w="{width}"/>' for width in widths)
        paragraphs.append('</w:tblGrid>')
        for i, row in enumerate([headers, *rows]):
            paragraphs.append('<w:tr><w:trPr><w:cantSplit/>' + ('<w:tblHeader/>' if not i else '') + '</w:trPr>')
            for j, value in enumerate(row):
                fill = "20232A" if not i else ("F1F3F6" if i % 2 else "FFFFFF")
                color = "FFFFFF" if not i else (COLORS[i-1] if colored and not j else "20232A")
                paragraphs.append(f'<w:tc><w:tcPr><w:tcW w:w="{widths[j]}" w:type="dxa"/>'
                                  f'<w:shd w:val="clear" w:fill="{fill}"/></w:tcPr>')
                paragraph(value, 18, not i or (colored and not j), color)
                paragraphs.append('</w:tc>')
            paragraphs.append('</w:tr>')
        paragraphs.append('</w:tbl>')

    paragraph("CURVATIVE PARAMETER    /    " + tr("Модель Маргулеса", "Margules model"), 20, True)
    paragraph(ds["title"], 32, True)
    timestamp = datetime.fromisoformat(payload["created_at"]).strftime("%Y-%m-%d %H:%M %Z")
    paragraph(f'{timestamp}    ·    T = {ds["temperature"]} K')
    if pressure:
        a, b = ds["saturation"]
        paragraph(tr("Общее давление", "Total pressure") + f"    ·    P₁⁰ = {a} {unit}    ·    P₂⁰ = {b} {unit}")
    else:
        paragraph(tr("Избыточная энергия Гиббса", "Excess Gibbs energy") + "    ·    Gᴱ = RT x₁ x₂ (x₁ A₁₂ + x₂ A₂₁)")
    rows = []
    limited = []
    details = []
    for run in runs:
        params, metrics = run["params"], run["metrics"]
        status = {True: tr("Да", "Yes"), False: tr("Нет", "No"), None: "—"}
        name = run["method_label"]
        if lang == "en":
            name = METHOD_NAMES.get(run["method"], name)
        reason = metrics.get("stop_reason", "unknown")
        detail = tr(*STOP_REASONS.get(reason, STOP_REASONS["unknown"]))
        if "seed" in metrics:
            detail += f" · seed={metrics['seed']} · {metrics['rng']} · NumPy {metrics['numpy_version']}"
        details.append(f"{name} — {detail}")
        if run.get("converged") is False and reason != "stagnation":
            limited.append(name)
        rmse = metrics.get("rmse")
        rows.append([name, f'{params["a12"]:.{digits}g}', f'{params["a21"]:.{digits}g}',
                     f"{rmse:.6g}" if rmse is not None else "—", run["iterations"], status[run.get("converged")]])
    table([tr("Метод", "Method"), "A₁₂", "A₂₁", "RMSE, " + unit, tr("Итерации", "Iterations"),
           tr("Сходимость", "Converged")], rows, [2850, 1350, 1350, 1450, 1200, 1400], chart)
    for detail in details:
        paragraph(detail, 18)
    if limited:
        paragraph(tr("Достигнут лимит итераций", "Iteration limit reached") + " · " + ", ".join(limited),
                  20, True)
        paragraph(tr("Для этих методов критерий остановки не выполнен. Проверьте параметры перед пересчётом.",
                     "These methods did not meet the stopping criterion. Check the parameters before reuse."), 18)
    if chart:
        paragraph(tr("Модель и эксперимент", "Model and experiment"), 25, True)
        paragraphs.append(DRAWING)
        paragraph(tr("Точки обозначают измерения. Цвета линий соответствуют методам в таблице.",
                     "Dots show measurements. Line colors match the methods in the table."), 18)
    if points:
        x = [point["x2"] for point in points]
        paragraph(tr("Диапазон измерений", "Measured range") + f" · {min(x):.12g} ≤ x₂ ≤ {max(x):.12g}", 18)
    if chart and len(runs) > 1:
        paragraph(tr("Близкие кривые могут перекрываться.", "Closely matching curves may overlap."), 18)
    if measurements:
        paragraph(tr("Измерения", "Measurements"), 25, True)
        table(["x₂", tr("Эксперимент", "Experiment") + ", " + unit],
              [[row["x2"], row["gexp"]] for row in points], [3800, 5800])
    paragraphs.append('<w:sectPr><w:pgSz w:w="11906" w:h="16838"/>'
                      '<w:pgMar w:top="1050" w:right="1100" w:bottom="1050" w:left="1100" '
                      'w:header="500" w:footer="500" w:gutter="0"/></w:sectPr>')
    buf = io.BytesIO()
    with ZipFile(buf, "w", ZIP_DEFLATED) as package:
        package.writestr("[Content_Types].xml",
                         f'<Types xmlns="{NS}/package/2006/content-types">'
                         '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                         '<Default Extension="png" ContentType="image/png"/>'
                         f'<Override PartName="/word/document.xml" ContentType="{DOCX}.main+xml"/></Types>')
        package.writestr("_rels/.rels",
                         f'<Relationships xmlns="{NS}/package/2006/relationships">'
                         f'<Relationship Id="rId1" Type="{NS}/officeDocument/2006/relationships/officeDocument" '
                         'Target="word/document.xml"/></Relationships>')
        if chart:
            package.writestr("word/media/fit.png", plot_png(runs, points, pressure))
            package.writestr("word/_rels/document.xml.rels",
                             f'<Relationships xmlns="{NS}/package/2006/relationships">'
                             f'<Relationship Id="fit" Type="{NS}/officeDocument/2006/relationships/image" '
                             'Target="media/fit.png"/></Relationships>')
        package.writestr("word/document.xml",
                         f'<w:document xmlns:w="{NS}/wordprocessingml/2006/main"><w:body>'
                         + "".join(paragraphs) + "</w:body></w:document>")
    return buf.getvalue()


def export_report(payload, kind, csv_data, lang="ru", **options):
    runs = payload.get("runs") or [payload]
    report = report_docx(payload, runs, lang, **options)
    if kind == "docx":
        content, mime = report, DOCX
    else:
        buf = io.BytesIO()
        with ZipFile(buf, "w", ZIP_DEFLATED) as package:
            package.writestr("report.docx", report)
            package.writestr("results.csv", csv_data)
            package.writestr("results.json", json.dumps(payload, ensure_ascii=False, indent=2))
            package.write(Path(__file__).with_name("replot.py"), "replot.py")
            formulas = []
            for run in runs:
                metrics = run["metrics"]
                formulas.append("% stop_reason=" + metrics.get("stop_reason", "unknown"))
                if "seed" in metrics:
                    formulas.append(f"% seed={metrics['seed']} rng={metrics['rng']} numpy={metrics['numpy_version']}")
                status = run.get("converged")
                if status is not True:
                    warning = "not converged" if status is False else "convergence unknown"
                    formulas.append(r"\noindent\textbf{" + warning + r"}\par")
                params = run["params"]
                formulas.append(r"\[ A_{12} = " + f'{params["a12"]:.10f}' + r",\quad A_{21} = "
                                + f'{params["a21"]:.10f}' + r" \]")
            package.writestr("parameters.tex", "\n".join(formulas))
            package.writestr("README.txt", "Run python replot.py with Python 3 and matplotlib to recreate fit.svg.\n"
                             "The plot uses stored model curves. No optimization is rerun.\n"
                             "parameters.tex follows the method order in results.json.\n"
                             "x2 is the mole fraction of component 2. Units are K, J/mol and kPa.\n")
        content, mime = buf.getvalue(), "application/zip"
    return HttpResponse(content, content_type=mime, headers={
        "Content-Disposition": f'attachment; filename="curvative-{payload["result_id"]}.{kind}"'})
