# نتایج اجرای پروژه

ورودی اصلی شامل ۶۵٬۲۵۳٬۱۰۴ سفر از ژانویهٔ ۲۰۲۴ تا ژوئن ۲۰۲۵ است. فایل TSV آماده‌شده ۵٬۷۲۰٬۶۹۷٬۰۸۰ بایت حجم دارد. شمارش مستقل Python روی فایل محلی، ۲۶۳ دسته را ثبت کرد.

## مقایسهٔ زمان اجرا

| سری | Worker | Split (MiB) | MapTask | ReduceTask | میانگین (ثانیه) | انحراف معیار (ثانیه) |
|---|---:|---:|---:|---:|---:|---:|
| تعداد Worker | ۱ | ۱۲۸ | ۴۳ | ۱ | ۱۳۰٫۴۰۸ | ۱٫۶۸۴ |
| تعداد Worker | ۵ | ۱۲۸ | ۴۳ | ۱ | ۴۴٫۲۲۹ | ۲٫۸۷۹ |
| تعداد Worker | ۱۰ | ۱۲۸ | ۴۳ | ۱ | ۴۷٫۵۰۳ | ۰٫۸۸۵ |
| اندازهٔ Split | ۵ | ۱۲۸ | ۴۳ | ۱ | ۴۵٫۶۴۹ | ۰٫۸۹۴ |
| اندازهٔ Split | ۵ | ۲۵۶ | ۲۲ | ۱ | ۳۵٫۸۹۰ | ۱٫۸۴۰ |
| اندازهٔ Split | ۵ | ۵۱۲ | ۱۱ | ۱ | ۲۸٫۵۵۰ | ۰٫۲۰۲ |

هر ردیف حاصل سه اجرای معتبر است و هر ۱۸ خروجی با Python برابر بودند. در حالت ۱۰ Worker و کل سری Split، سقف ۱۵ Mapper هم‌زمان برای رعایت ظرفیت حافظهٔ Docker اعمال شد.

## فایل‌های اجرای اصلی

- [منبع ماهانه، ستون‌ها، اندازه و تعداد رکوردهای ورودی](benchmark-0cffa803/dataset-manifest.json)
- [مشخصات میزبان ویندوز](benchmark-0cffa803/host-info.txt) و [منابع قابل استفادهٔ Docker](benchmark-0cffa803/docker-info.txt)
- [زمان‌گیری و اعتبارسنجی هر تکرار](benchmark-0cffa803/trials.csv)
- [میانگین زمان و انحراف معیار هر حالت](benchmark-0cffa803/summary.csv)
- [زمان انتقال هر ورودی به HDFS](benchmark-0cffa803/ingest.csv)
- [فایل ورودی باقی‌مانده در HDFS](benchmark-0cffa803/final-hdfs-ls.txt) و [گزارش سلامت HDFS](benchmark-0cffa803/final-hdfs-fsck.txt)
- [تعداد مستقل Python برای تمام دسته‌ها](benchmark-0cffa803/python-counts.json)
- [نمودار تعداد Worker](benchmark-0cffa803/workers.png) و [نمودار اندازهٔ Input Split](benchmark-0cffa803/splits.png)
- [پوشهٔ لاگ‌های Job و وضعیت HDFS و YARN](benchmark-0cffa803/)
- [وضعیت کانتینرها هنگام کمبود حافظه و تلاش دوبارهٔ ۱۰ Worker](benchmark-0cffa803/oom-recovery.txt)

در هر پوشهٔ حالت، `trial-N.log` لاگ Hadoop، `trial-N.tsv` خروجی واقعی Reduce و فایل‌های `hdfs-ls.txt` و `hdfs-blocks.txt` محل و اندازهٔ ورودی ذخیره‌شده را نشان می‌دهند. حالت‌های Split از همان [ورودی مشترک سری Split](benchmark-0cffa803/splits-w5-s128/hdfs-ls.txt) استفاده کردند.

## تصاویر و آزمون اولیه

- [رابط NameNode روی پورت ۹۸۷۰](screenshots/namenode.png)
- [دو DataNode فعال در کلاستر پایه](screenshots/datanodes.png)
- [رابط ResourceManager روی پورت ۸۰۸۸](screenshots/resourcemanager.png)
- [ResourceManager در اجرای پایه با دو Worker](smoke-d452f560/resourcemanager-baseline.png)
- [Jobهای تکمیل‌شدهٔ آزمایش در ResourceManager](screenshots/jobs.png)
- [لاگ و نتیجهٔ آزمون سریع سه‌رکوردی](smoke-d452f560/)
