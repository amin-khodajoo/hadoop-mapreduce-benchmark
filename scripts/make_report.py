import argparse
import csv
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.opc.constants import RELATIONSHIP_TYPE
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor


DISCUSSION = [
    ("آیا زمان همیشه با افزایش Worker کاهش می‌یابد؟",
     "تعداد Worker فقط سقف اجرای هم‌زمان را تغییر می‌دهد. اگر تعداد Splitها، سهم منابع میزبان یا تأخیر دیسک عامل محدودکننده باشد، افزودن Worker می‌تواند اثر کمی داشته باشد یا زمان را بیشتر کند."),
    ("چرا دادهٔ کوچک سود کمتری می‌برد؟",
     "ارسال Job، راه‌اندازی ApplicationMaster، تخصیص Container، شروع JVM و نوشتن خروجی هزینهٔ ثابتی دارند. وقتی پردازش رکوردها کوتاه است یا Splitها کم‌اند، این هزینه سهم بیشتری در زمان کل دارد."),
    ("شبکه چه تأثیری دارد؟",
     "Mapper می‌تواند بلوک محلی یا بلوک Worker دیگری را بخواند. در مرحلهٔ Shuffle، Reducer خروجی‌های میانی را از Mapperها می‌گیرد. Combiner مقدار دادهٔ انتقالی را کم می‌کند. شبکهٔ مجازی Docker و خواندن غیرمحلی با منابع مشترک میزبان اندازه‌گیری شده‌اند."),
    ("اندازهٔ Split چه اثری دارد؟",
     "Split کوچک‌تر معمولاً MapTask بیشتری ایجاد می‌کند و امکان موازی‌سازی را بالا می‌برد. شروع تعداد بیشتری JVM و مدیریت Taskها نیز هزینه دارد. Split بزرگ‌تر تعداد Taskها را کم می‌کند و ممکن است بخشی از ظرفیت Workerها را بیکار بگذارد."),
    ("چرا افزایش سرعت خطی نیست؟",
     "ApplicationMaster، مرحلهٔ نهایی Reduce و عملیات مشترک HDFS کاملاً با تعداد Workerها مقیاس نمی‌گیرند. توزیع بلوک‌ها، صف YARN و سهم ثابت CPU و حافظهٔ میزبان نیز سرعت مؤثر را محدود می‌کنند."),
    ("CPU، RAM، دیسک و Shuffle چه نقشی دارند؟",
     "CPU برای تجزیهٔ خط و جمع‌زدن، RAM برای JVM و بافرهای Map، و دیسک برای بلوک‌های HDFS و فایل‌های میانی استفاده می‌شود. در صورت پر شدن بافر، سرریز داده به دیسک و ادغام فایل‌ها زمان می‌برد. کش سیستم فایل و فعالیت هم‌زمان میزبان هم باعث تغییر زمان تکرارها می‌شوند."),
]


def load_csv(path):
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def make_chart(rows, series, key, label, directory):
    points = sorted((row for row in rows if row["series"] == series),
                    key=lambda row: int(row[key]))
    if not points:
        return None
    xs = [int(row[key]) for row in points]
    means = [float(row["mean_seconds"]) for row in points]
    stdev = [float(row["stdev_seconds"] or 0) for row in points]
    fig, axis = plt.subplots(figsize=(7.1, 3.8), layout="constrained")
    axis.errorbar(xs, means, yerr=stdev, color="#126782", marker="o",
                  capsize=5, linewidth=2)
    for x, mean in zip(xs, means):
        axis.annotate(f"{mean:.1f} s", (x, mean), xytext=(0, 10),
                      textcoords="offset points", ha="center", fontsize=9)
    axis.set(title=f"Execution time vs {label[0].lower() + label[1:]}", xlabel=label,
             ylabel="Wall-clock time (seconds)", xticks=xs)
    axis.set_ylim(0, max(mean + std for mean, std in zip(means, stdev)) * 1.22)
    axis.grid(axis="y", alpha=0.25)
    path = directory / f"{series}.png"
    fig.savefig(path, dpi=180)
    plt.close(fig)
    return path


def direction(paragraph, rtl=True):
    props = paragraph._p.get_or_add_pPr()
    bidi = OxmlElement("w:bidi")
    bidi.set(qn("w:val"), "1" if rtl else "0")
    props.append(bidi)
    # Word resolves start to the right margin for bidirectional paragraphs.
    props.get_or_add_jc().set(qn("w:val"), "start")
    if rtl:
        for run in paragraph.runs:
            run.font.rtl = True


def para(doc, text, style=None, rtl=True):
    paragraph = doc.add_paragraph(text, style)
    direction(paragraph, rtl)
    return paragraph


def table(doc, headers, rows):
    result = doc.add_table(rows=1, cols=len(headers))
    result.style = "Light Shading Accent 1"
    result.rows[0]._tr.get_or_add_trPr().append(OxmlElement("w:tblHeader"))
    for row_idx, values in enumerate([headers, *rows]):
        cells = result.rows[0].cells if row_idx == 0 else result.add_row().cells
        for cell, value in zip(cells, values):
            cell.text = str(value)
            for paragraph in cell.paragraphs:
                direction(paragraph, any("\u0600" <= char <= "\u06ff" for char in str(value)))
                paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
                paragraph.paragraph_format.space_after = Pt(3)
                for run in paragraph.runs:
                    run.font.size = Pt(10)


def picture(doc, path, caption):
    if not path or not path.exists():
        return
    paragraph = doc.add_paragraph()
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    paragraph.paragraph_format.keep_with_next = True
    paragraph.add_run().add_picture(str(path), width=Inches(6.1))
    para(doc, caption, "Caption")


def source_link(doc, label, url):
    p = para(doc, "", rtl=False)
    link = OxmlElement("w:hyperlink")
    link.set(qn("r:id"), doc.part.relate_to(url, RELATIONSHIP_TYPE.HYPERLINK, is_external=True))
    run = OxmlElement("w:r")
    text = OxmlElement("w:t")
    text.text = label
    run.append(text)
    link.append(run)
    p._p.append(link)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("run", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--student-id")
    parser.add_argument("--screenshots", type=Path, default=Path("results/screenshots"))
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.run.mkdir(parents=True, exist_ok=True)
    summary = load_csv(args.run / "summary.csv")
    trials = load_csv(args.run / "trials.csv")
    ingests = load_csv(args.run / "ingest.csv")
    manifest_path = args.run / "dataset-manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else {}
    charts = [(make_chart(summary, "workers", "workers", "Number of workers", args.run),
               "زمان اجرای Job در برابر تعداد Workerها. میلهٔ خطا انحراف معیار است."),
              (make_chart(summary, "splits", "split_mib", "Input split size (MiB)", args.run),
               "زمان اجرای Job در برابر اندازهٔ Input Split. میلهٔ خطا انحراف معیار است.")]

    doc = Document()
    doc.core_properties.author = "محمدامین خداجو"
    doc.core_properties.title = "پیاده‌سازی و ارزیابی پردازش توزیع‌شده با Hadoop"
    doc.core_properties.subject = "پروژهٔ عملی شمارهٔ ۱"
    for name in ("Normal", "Title", "Heading 1", "Caption"):
        style = doc.styles[name]
        style.font.name = "Times New Roman"
        style.font.color.rgb = RGBColor.from_string("000000")
        style.font.size = Pt({"Normal": 12, "Title": 18, "Heading 1": 15, "Caption": 10}[name])
        fonts = style.element.get_or_add_rPr().rFonts
        fonts.set(qn("w:cs"), "Times New Roman")
        lang = OxmlElement("w:lang")
        lang.set(qn("w:bidi"), "fa-IR")
        style.element.get_or_add_rPr().append(lang)
    normal = doc.styles["Normal"].paragraph_format
    for border in doc.styles["Title"].element.xpath("./w:pPr/w:pBdr/w:bottom"):
        border.set(qn("w:val"), "nil")
    normal.line_spacing = 1.1
    normal.space_after = Pt(6)
    for side in ("top", "bottom", "left", "right"):
        setattr(doc.sections[0], side + "_margin", Inches(1))
    footer = doc.sections[0].footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    page_number = OxmlElement("w:fldSimple")
    page_number.set(qn("w:instr"), "PAGE")
    footer._p.append(page_number)

    para(doc, "پیاده‌سازی و ارزیابی پردازش توزیع‌شده با Hadoop", "Title")
    para(doc, "گزارش پروژهٔ عملی شمارهٔ ۱")
    para(doc, "محمدامین خداجو")
    if args.student_id:
        para(doc, f"شمارهٔ دانشجویی {args.student_id}")
    para(doc, "هدف و روش", "Heading 1")
    para(doc, "این پروژه تعداد سفرهای تاکسی را برای هر منطقهٔ سوارشدن محاسبه و اثر تغییر تعداد Workerها و اندازهٔ Input Split را بررسی می‌کند. پیاده‌سازی با Hadoop 3.4.2، Java MapReduce، HDFS و YARN انجام می‌شود.")

    para(doc, "زیرساخت و اجرای کلاستر", "Heading 1")
    para(doc, "NameNode فراداده و مکان بلوک‌ها را نگه می‌دارد. هر Worker یک DataNode برای نگهداری بلوک و یک NodeManager برای اجرای Taskها دارد. ResourceManager ظرفیت منابع و وضعیت Jobها را مدیریت می‌کند. در حالت اولیه دو Worker با Docker Compose تعریف شده‌اند. آزمایش‌ها روی یک سیستم ویندوز با Docker Desktop انجام می‌شوند.")
    para(doc, "از پوشهٔ پروژه، پس از شروع Docker Desktop و نصب PyArrow در Python، فرمان‌های زیر ترتیب اجرای پروژه را نشان می‌دهند. جزئیات اجرای دستی در README آمده است.")
    for command in ("docker compose build namenode", "docker compose up -d --no-build",
                    "python scripts/benchmark.py --smoke",
                    "python scripts/prepare_data.py --target-gib 5",
                    "python scripts/benchmark.py"):
        para(doc, command, rtl=False)
    if (args.run / "docker-info.txt").exists():
        para(doc, (args.run / "docker-info.txt").read_text(encoding="utf-8").strip(), rtl=False)
    hardware = args.run / "host-info.txt"
    if hardware.exists():
        para(doc, hardware.read_text(encoding="utf-8").strip(), rtl=False)
    for name, caption in (("namenode.png", "داشبورد NameNode روی پورت ۹۸۷۰"),
                          ("resourcemanager.png", "داشبورد ResourceManager روی پورت ۸۰۸۸ پس از آزمایش‌ها"),
                          ("datanodes.png", "وضعیت DataNodeهای فعال کلاستر پایه")):
        picture(doc, args.screenshots / name, caption)

    para(doc, "منبع و بارگذاری داده در HDFS", "Heading 1")
    para(doc, "داده از Yellow Taxi Trip Records منتشرشده توسط NYC Taxi & Limousine Commission می‌آید. شناسهٔ منطقهٔ سوارشدن، PULocationID، به ستون category تبدیل شده است. فیلدهای زمان، مقصد، مسافت و کرایه نگه داشته شده‌اند. در TSV بدون سرستون و بدون فشرده‌سازی، هر خط یک سفر و کلید UNKNOWN نمایندهٔ شناسهٔ خالی است.")
    if manifest:
        months = [source["month"] for source in manifest["sources"]]
        size = manifest["dataset_bytes"]
        rows = manifest["rows"]
        para(doc, f"بازهٔ ورودی {months[0]} تا {months[-1]} است. فایل {size:,} بایت، معادل {size / 1024**3:.3f} GiB و شامل {rows:,} سفر است.")
    para(doc, "hdfs dfs -put /input-local/trips.tsv /input/trips.tsv", rtl=False)
    para(doc, "hdfs dfs -ls /input", rtl=False)
    para(doc, "فرمان ls حجم و مسیر ورودی را گزارش می‌کند. فرمان fsck مکان بلوک‌ها را نشان می‌دهد. زمان put برای هر حالت جداگانه اندازه‌گیری می‌شود.")
    if ingests:
        table(doc, ["حالت", "Worker", "زمان انتقال (ثانیه)"],
              [(row["condition"], row["workers"], row["put_seconds"]) for row in ingests])
    hdfs_listing = sorted(args.run.glob("*/hdfs-ls.txt"))
    if hdfs_listing:
        rows = [line for line in hdfs_listing[-1].read_text(encoding="utf-8").splitlines()
                if line.rstrip().endswith("/trips.tsv")]
        if rows:
            para(doc, "نمونهٔ ثبت وجود فایل در HDFS")
            para(doc, rows[0], rtl=False)

    para(doc, "چرخهٔ MapReduce و اعتبارسنجی", "Heading 1")
    para(doc, "در آزمون اولیه روی دو Worker، Hadoop و Python برای سه رکورد و دو دسته به نتیجهٔ یکسان رسیدند. اجرای آزمون اولیه ۱۸٫۱۸۵ ثانیه طول کشید و در جدول اندازه‌گیری ورودی اصلی وارد نشد.")
    para(doc, "TextInputFormat فایل را به چند Split تقسیم می‌کند. Mapper برای هر سفر یک زوج از دسته و عدد یک تولید می‌کند. Combiner جمع‌های محلی را محاسبه می‌کند. در Shuffle و Sort، رکوردهای دارای کلید یکسان کنار هم می‌آیند. Reducer مقادیر را با شمارندهٔ ۶۴ بیتی جمع و نتیجه را در HDFS ثبت می‌کند.")
    para(doc, "Python فایل محلی را خط‌به‌خط می‌خواند و تعداد هر دسته را مستقل محاسبه می‌کند. برای هر Job کلیدها و تعداد تمام دسته‌ها با خروجی Python مقایسه می‌شوند. برنامه در صورت مشاهدهٔ اختلاف یا دستهٔ تکراری در خروجی متوقف می‌شود.")
    counts_file = args.run / "python-counts.json"
    if counts_file.exists():
        counts = json.loads(counts_file.read_text(encoding="utf-8"))
        para(doc, f"Python {sum(counts.values()):,} رکورد در {len(counts)} دسته شمرد. از {len(trials)} اجرای ثبت‌شده، {sum(row['validation'].startswith('MATCH:') for row in trials)} اجرا با شمارش Python برابر بود.")
    picture(doc, args.screenshots / "jobs.png", "وضعیت اجرای Jobهای ثبت‌شده در YARN")

    para(doc, "طراحی و نتایج آزمایش عملکرد", "Heading 1")
    para(doc, "آزمایش تعداد Worker با Split ثابت ۱۲۸ MiB و آزمایش اندازهٔ Split با ۵ Worker طراحی شد. اندازهٔ بلوک HDFS برابر ۵۱۲ MiB، ضریب تکثیر برابر ۱ و تعداد Reducer برابر ۱ بود. زمان دیواری از ارسال Job تا تکمیل اندازه‌گیری شد. بارگذاری ورودی، تغییر مقیاس و اعتبارسنجی خارج از این بازه‌اند.")
    para(doc, "در سری Worker، ورودی یکسان پس از ثبت گره‌های فعال در هر حالت دوباره به HDFS منتقل شد. در سری Split، هر سه اندازه از همان فایل و همان بلوک‌های ذخیره‌شده استفاده کردند.")
    if summary:
        table(doc, ["سری", "Worker", "Split MiB", "Map", "Reduce", "تکرار", "میانگین s", "انحراف s"],
              [(row["series"], row["workers"], row["split_mib"], row["map_tasks"],
                row["reduce_tasks"], row["trials"], row["mean_seconds"], row["stdev_seconds"])
               for row in summary])
    else:
        para(doc, "در زمان تهیهٔ این نسخه، نتیجهٔ اندازه‌گیری‌شده برای مقایسهٔ عملکرد ثبت نشده بود.")
    for path, caption in charts:
        picture(doc, path, caption)
    if trials:
        para(doc, "زمان هر تکرار در پروندهٔ trials.csv همراه با حجم ورودی، شمار Taskها، تعداد تلاش‌ها و نتیجهٔ اعتبارسنجی ثبت شده است.")
        conditions = {}
        for row in trials:
            key = row["series"], row["workers"], row["split_mib"]
            conditions.setdefault(key, []).append(row)
        table(doc, ["سری", "Worker", "Split MiB", "تکرار ۱ (s)", "تکرار ۲ (s)", "تکرار ۳ (s)"],
              [(*key, *(entry["wall_seconds"] for entry in group),
                *["—"] * (3 - len(group))) for key, group in conditions.items()])
    if len(trials) != 18:
        para(doc, f"این نسخه {len(trials)} اجرای ثبت‌شده از ۱۸ اجرای آزمون کامل را پوشش می‌دهد.")

    para(doc, "تحلیل فنی", "Heading 1")
    for series, key, label in (("workers", "workers", "Worker"), ("splits", "split_mib", "MiB")):
        points = [row for row in summary if row["series"] == series]
        if len(points) > 1:
            fastest = min(points, key=lambda row: float(row["mean_seconds"]))
            first = points[0]
            ratio = float(first["mean_seconds"]) / float(fastest["mean_seconds"])
            para(doc, f"در سری {series}، کمترین میانگین برای {fastest[key]} {label} و برابر {fastest['mean_seconds']} ثانیه بود. نسبت زمان حالت اول به این حالت {ratio:.2f} است.")
    split_metrics = [row for row in summary if row["series"] == "splits"]
    if len(split_metrics) == 3:
        pairs = "، ".join(f"{row['split_mib']} MiB با {row['map_tasks']} MapTask"
                          for row in split_metrics)
        para(doc, f"در سری Split با ۵ Worker، لاگ ارسال Job این تعداد Split را ثبت کرد. {pairs}.")
    if trials and "shuffle_bytes" in trials[0]:
        shuffle = [int(row["shuffle_bytes"]) for row in trials]
        para(doc, f"شمارندهٔ Reduce shuffle bytes برای خروجی میانی Jobها از {min(shuffle):,} تا {max(shuffle):,} بایت بود. هر Mapper جمع‌های محلی دسته‌ها را با Combiner کوچک می‌کند. خواندن بلوک‌ها و انتقال اولیهٔ HDFS جدا از این شمارنده انجام می‌شوند.")
    for question, answer in DISCUSSION:
        lead = para(doc, question)
        lead.paragraph_format.keep_with_next = True
        lead.runs[0].bold = True
        para(doc, answer)
    para(doc, "محدودیت آزمایش", "Heading 1")
    para(doc, "Workerها روی یک میزبان قرار دارند و دیسک، CPU و RAM را به اشتراک می‌گذارند. بلوک‌های HDFS با تکثیر یک ممکن است میان Workerها به‌صورت نابرابر پخش شوند. اجراها پشت سر هم انجام شدند و کش سیستم‌عامل عمداً پاک نشد. نتایج محیط تک‌میزبانه را توصیف می‌کنند و برای کلاستر فیزیکی چندمیزبانه به اندازه‌گیری جداگانه نیاز است.")
    para(doc, "رفع مشکلات هنگام آماده‌سازی", "Heading 1")
    para(doc, "در بررسی اولیه موتور کانتینرهای Linux پاسخ نداد. برنامهٔ Docker Desktop مستقیماً راه‌اندازی و اتصال موتور دوباره بررسی شد. Bash داخل ایمیج از گزینهٔ wait -n پشتیبانی نمی‌کرد. اسکریپت Worker با Bash موجود سازگار شد. دریافت یکی از فایل‌های Parquet ناقص بود. فایل دوباره دریافت شد و کنترل اندازه و نشانگر پایانی Parquet به اسکریپت اضافه شد.")
    para(doc, "پس از اولین کاهش مقیاس، YARN تا پایان مهلت پیش‌فرض NodeManager متوقف‌شده را فعال گزارش می‌کرد. کلید مهلت تشخیص NodeManager اصلاح و روی ۳۰ ثانیه تنظیم شد. مجموعهٔ زمان‌گیری پس از این اصلاح دوباره آغاز شد.")
    para(doc, "بازسازی Workerها بلوک‌های آزمون سه‌رکوردی را از بین برد و NameNode در حالت امن ماند. مسیر همان آزمون در HDFS پاک و NameNode از حالت امن خارج شد. لاگ و نتیجهٔ آزمون روی میزبان باقی ماند. اسکریپت اکنون بعد از ذخیرهٔ شواهد محلی، مسیر آزمون سریع و مسیرهای سری Worker را پیش از حذف کانتینرها پاک می‌کند.")
    if (args.run / "oom-recovery.txt").exists():
        para(doc, "نخستین تلاش ۱۰ Worker از ظرفیت حافظهٔ Docker گذشت و ResourceManager و دو Worker با وضعیت OOMKilled متوقف شدند. همان کانتینرها دوباره شروع شدند و fsck سالم بودن فایل ورودی را تأیید کرد. تلاش ناموفق در لاگ نگهداری و از میانگین کنار گذاشته شد.")
        para(doc, "برای اجرای دوبارهٔ حالت ۱۰ Worker و کل سری Split، سقف ۱۵ Mapper هم‌زمان در هر Job اعمال شد. ظرفیت حافظهٔ اعلام‌شدهٔ YARN در حالت‌های ۱ و ۵ Worker حداکثر ۳ و ۱۵ کانتینر ۵۱۲ MiB بود و ApplicationMaster هم از همین ظرفیت استفاده می‌کرد. بنابراین سقف جدید موازی‌سازی قابل‌دسترس در آن دو حالت را محدود نمی‌کرد. نتیجهٔ ۱۰ Worker با همین سقف حافظه و هم‌زمانی تفسیر می‌شود.")

    para(doc, "منابع", "Heading 1")
    source_link(doc, "NYC TLC Trip Record Data",
                "https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page")
    source_link(doc, "Apache Hadoop 3.4.2 MapReduce Tutorial",
                "https://hadoop.apache.org/docs/r3.4.2/hadoop-mapreduce-client/hadoop-mapreduce-client-core/MapReduceTutorial.html")
    source_link(doc, "Apache Hadoop 3.4.2 HDFS Architecture",
                "https://hadoop.apache.org/docs/r3.4.2/hadoop-project-dist/hadoop-hdfs/HdfsDesign.html")
    doc.save(args.output)


if __name__ == "__main__":
    main()
