# پروژهٔ عملی Hadoop و ارزیابی MapReduce

این پروژه سفرهای تاکسی نیویورک را بر اساس منطقهٔ سوارشدن می‌شمارد. کلاستر Apache Hadoop 3.4.2 در Docker Compose اجرا می‌شود، فایل ورودی در HDFS قرار می‌گیرد و یک Job جاوا در YARN نتیجهٔ معادل `GROUP BY category` را تولید می‌کند. شمارش مستقل Python تک‌تک دسته‌ها و تعداد رکوردهای آن‌ها را با خروجی Hadoop مقایسه می‌کند.

[گزارش فارسی Word](docs/report-fa.docx)

## معماری

| سرویس | نقش | تعداد اولیه |
|---|---|---:|
| NameNode | نگهداری فرادادهٔ HDFS و مکان بلوک‌ها | ۱ |
| DataNode | نگهداری بلوک‌های واقعی داده | ۲ |
| ResourceManager | تخصیص منابع YARN و پیگیری برنامه‌ها | ۱ |
| NodeManager | راه‌اندازی و پایش Taskها روی Worker | ۲ |

هر replica از سرویس `worker` یک DataNode و یک NodeManager اجرا می‌کند. NameNode و ResourceManager هنگام تغییر مقیاس ثابت می‌مانند. رابط‌ها روی `127.0.0.1` در دسترس‌اند. تنظیمات XML در `conf/` و نقطهٔ شروع فرایندها در `docker/start.sh` قرار دارند.

## پیش‌نیازها و راه‌اندازی

Docker Desktop را در حالت کانتینرهای Linux اجرا کنید. برای تهیهٔ داده و ابزارهای آزمایش به Python 3.10 یا جدیدتر، دسترسی به اینترنت و چند گیگابایت فضای آزاد برای ایمیج‌ها، دادهٔ محلی و HDFS نیاز دارید. کد جاوا داخل مرحلهٔ Maven در Docker ساخته می‌شود.

```powershell
docker info
docker compose config --quiet
docker compose build namenode
docker compose up -d --no-build
docker compose ps
docker compose exec -T namenode hdfs dfsadmin -report -live
docker compose exec -T namenode yarn node -list -states RUNNING
```

کلاستر پایه باید دو DataNode زنده و دو NodeManager با وضعیت RUNNING داشته باشد.

- [داشبورد NameNode روی پورت ۹۸۷۰](http://127.0.0.1:9870/)
- [داشبورد ResourceManager روی پورت ۸۰۸۸](http://127.0.0.1:8088/cluster)

## داده و آماده‌سازی

داده از فایل‌های ماهانهٔ Yellow Taxi Trip Records دریافت می‌شود. `PULocationID` در ستون اول با نام `category` ذخیره می‌شود. فیلدهای زمان، منطقهٔ مقصد، مسافت و کرایه نیز در ورودی باقی می‌مانند. فایل خروجی TSV بدون سرستون و بدون فشرده‌سازی است و هر خط یک سفر دارد. منطقهٔ خالی با `UNKNOWN` ثبت می‌شود. [منبع داده در وبگاه NYC TLC](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page)

```powershell
python -m pip install pyarrow
python scripts/prepare_data.py --target-gib 5
Get-Content data/manifest.json
```

اسکریپت ماه‌ها را به ترتیب می‌خواند و وقتی حجم فایل پس از یک ماه کامل به هدف رسید، کار را تمام می‌کند. `data/manifest.json` ماه‌ها، نشانی فایل‌های اصلی، حجم و شمار رکوردها را ثبت می‌کند. برای اجرای اصلی حداقل ۱ GiB لازم است و می‌توان هدف را با `--target-gib 1` تغییر داد.

## آزمون سریع و اجرای دستی

```powershell
python scripts/benchmark.py --smoke
```

آزمون سریع روی سه رکورد اجرا می‌شود و باید دو دسته و سه رکورد را تأیید کند. برای اجرای دستی روی دادهٔ اصلی، از یک مسیر خروجی جدید در HDFS استفاده کنید.

```powershell
docker compose exec -T namenode hdfs dfsadmin -safemode wait
docker compose exec -T namenode hdfs dfs -mkdir -p /input
docker compose exec -T namenode hdfs dfs -put /input-local/trips.tsv /input/trips.tsv
docker compose exec -T namenode hdfs dfs -ls /input
docker compose exec -T namenode hdfs fsck /input -files -blocks -locations
docker compose exec -T namenode hadoop jar /opt/project/category-count.jar io.github.aminkhodajoo.CategoryCount -Dmapreduce.input.fileinputformat.split.maxsize=134217728 -Dmapreduce.job.running.map.limit=15 /input/trips.tsv /output/category-count
docker compose exec -T namenode hdfs dfs -cat /output/category-count/part-r-00000 | Set-Content -Encoding ascii data/hadoop-counts.tsv
python scripts/validate.py data/trips.tsv data/hadoop-counts.tsv
```

Mapper برای هر خط `(category, 1)` می‌فرستد. Combiner جمع‌های محلی را محاسبه می‌کند. Hadoop هنگام Shuffle و Sort کلیدهای یکسان را کنار هم می‌گذارد و Reducer تعداد نهایی هر منطقه را ثبت می‌کند. برنامهٔ Python از فایل محلی، دسته‌ها را مستقل از کد Java و HDFS می‌شمارد. اختلاف در یک دسته، اعتبارسنجی را با خطا متوقف می‌کند. [مستندات Apache Hadoop MapReduce](https://hadoop.apache.org/docs/r3.4.2/hadoop-mapreduce-client/hadoop-mapreduce-client-core/MapReduceTutorial.html)

## آزمایش عملکرد

```powershell
python scripts/benchmark.py
```

| سری | مقدار متغیر | مقدار ثابت | تکرار |
|---|---|---|---:|
| تعداد Worker | ۱، ۵، ۱۰ | Split برابر ۱۲۸ MiB | ۳ برای هر حالت |
| اندازهٔ Split | ۱۲۸، ۲۵۶، ۵۱۲ MiB | ۵ Worker | ۳ برای هر حالت |

- حجم بلوک HDFS در همهٔ حالت‌ها ۵۱۲ MiB، ضریب تکثیر ۱ و تعداد Reducer برابر ۱ است. Hadoop می‌تواند بلوک ۵۱۲ MiB را برای Splitهای کوچک‌تر به چند بخش منطقی تقسیم کند. تعداد Splitها از لاگ هر Job خوانده می‌شود و تعداد تلاش‌های Map جداگانه ثبت می‌شود.
- اسکریپت وضعیت HDFS و YARN را قبل از انتقال ورودی بررسی می‌کند. برای هر تعداد Worker، فایل یکسان دوباره بارگذاری می‌شود. در سری اندازهٔ Split، هر سه اندازه از همان فایل و بلوک‌های HDFS استفاده می‌کنند.
- زمان Job از ارسال تا اعلام تکمیل اندازه‌گیری می‌شود. زمان انتقال فایل در `ingest.csv` و زمان هر تکرار در `trials.csv` قرار می‌گیرد. `summary.csv` میانگین و انحراف معیار هر حالت را دارد.
- مسیر `results/benchmark-…/` شامل لاگ‌ها، خروجی هر Job، شمارش Python و محل بلوک‌هاست. پوشهٔ `results/` خروجی‌ها و تصاویر تحویلی را نیز نگه می‌دارد.
- کانتینرها CPU، RAM و دیسک یک میزبان ویندوز را در Docker Desktop به اشتراک می‌گذارند. نتایج رفتار همین میزبان را توصیف می‌کنند.
- اسکریپت حداکثر ۱۵ Mapper هم‌زمان برای هر Job درخواست می‌کند تا مصرف حافظه در توپولوژی ۱۰ Worker محدود شود. این سقف تعداد کل MapTaskهای Job را تغییر نمی‌دهد.

[جدول‌ها، نمودارها و تصاویر اجرای پروژه](results/README.md)

پس از رفع یک توقف و بازیابی کلاستر، می‌توان اجرای ناقص را با همان پوشهٔ نتایج و همان ورودی ادامه داد.

```powershell
python scripts/benchmark.py --resume results/benchmark-0cffa803
```

برای تولید دوبارهٔ دو نمودار و گزارش Word از یک پوشهٔ نتیجه، مسیر همان پوشه را به دستور زیر بدهید.

```powershell
python -m pip install matplotlib python-docx
$run = (Get-ChildItem results -Directory -Filter 'benchmark-*' |
  Sort-Object LastWriteTime -Descending | Select-Object -First 1).FullName
python scripts/make_report.py $run docs/report-fa.docx
```

## فایل‌های پروژه

| مسیر | کاربرد |
|---|---|
| `docker-compose.yml`، `Dockerfile`، `conf/` | ساخت و راه‌اندازی کلاستر |
| `src/main/java/` | Mapper، Combiner، Reducer و تنظیم Job |
| `scripts/prepare_data.py` | دریافت و تبدیل Parquet به TSV |
| `scripts/validate.py` | شمارش مستقل و مقایسهٔ خروجی |
| `scripts/benchmark.py` | اجرای آزمون سریع و آزمایش‌های اصلی |
| `scripts/make_report.py` | ساخت دو نمودار و گزارش Word از یک پوشهٔ نتایج |
| `scripts/capture.cjs` | ثبت تصویر از رابط‌های محلی Hadoop با Playwright و Microsoft Edge |
| `results/` | شواهد، اندازه‌گیری‌ها و نمودارها |
| `docs/` | نسخهٔ عمومی گزارش فارسی Word |

برای توقف موقت سرویس‌ها، `docker compose stop` را اجرا کنید. بلوک DataNode در فضای نوشتنی کانتینر ذخیره می‌شود. پس از حذف یا بازسازی Workerها، دادهٔ مربوط به آن‌ها باید دوباره وارد HDFS شود. ورودی آخرین حالت آزمایش تا زمان حفظ کانتینرهای آن حالت در HDFS باقی می‌ماند.
