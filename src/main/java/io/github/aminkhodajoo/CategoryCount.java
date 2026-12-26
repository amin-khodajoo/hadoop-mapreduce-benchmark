package io.github.aminkhodajoo;

import java.io.IOException;
import org.apache.hadoop.conf.Configured;
import org.apache.hadoop.fs.Path;
import org.apache.hadoop.io.LongWritable;
import org.apache.hadoop.io.Text;
import org.apache.hadoop.mapreduce.Job;
import org.apache.hadoop.mapreduce.Mapper;
import org.apache.hadoop.mapreduce.Reducer;
import org.apache.hadoop.mapreduce.lib.input.FileInputFormat;
import org.apache.hadoop.mapreduce.lib.input.TextInputFormat;
import org.apache.hadoop.mapreduce.lib.output.FileOutputFormat;
import org.apache.hadoop.mapreduce.lib.output.TextOutputFormat;
import org.apache.hadoop.util.Tool;
import org.apache.hadoop.util.ToolRunner;

public final class CategoryCount extends Configured implements Tool {
    public static final class CategoryMapper extends Mapper<LongWritable, Text, Text, LongWritable> {
        private static final LongWritable ONE = new LongWritable(1);
        private final Text category = new Text();

        @Override
        protected void map(LongWritable offset, Text row, Context context)
                throws IOException, InterruptedException {
            // The input contract is a headerless TSV with category in the first field.
            String record = row.toString();
            int delimiter = record.indexOf('\t');
            if (delimiter <= 0) {
                throw new IOException("Missing category or tab at byte offset " + offset);
            }
            category.set(record.substring(0, delimiter));
            context.write(category, ONE);
        }
    }

    public static final class SumReducer extends Reducer<Text, LongWritable, Text, LongWritable> {
        private final LongWritable count = new LongWritable();

        @Override
        protected void reduce(Text category, Iterable<LongWritable> values, Context context)
                throws IOException, InterruptedException {
            // The same associative sum handles local combining and final aggregation.
            long total = 0;
            for (LongWritable value : values) {
                total += value.get();
            }
            count.set(total);
            context.write(category, count);
        }
    }

    @Override
    public int run(String[] args) throws Exception {
        if (args.length != 2) {
            System.err.println("Usage: CategoryCount [-Dproperty=value] <input> <output>");
            return 2;
        }
        Job job = Job.getInstance(getConf(), "NYC TLC category count");
        job.setJarByClass(CategoryCount.class);
        job.setInputFormatClass(TextInputFormat.class);
        job.setMapperClass(CategoryMapper.class);
        job.setCombinerClass(SumReducer.class);
        job.setReducerClass(SumReducer.class);
        job.setOutputFormatClass(TextOutputFormat.class);
        job.setOutputKeyClass(Text.class);
        job.setOutputValueClass(LongWritable.class);
        job.setNumReduceTasks(1);
        // ToolRunner applies the split size passed with -D before Job is created.
        FileInputFormat.addInputPath(job, new Path(args[0]));
        FileOutputFormat.setOutputPath(job, new Path(args[1]));
        return job.waitForCompletion(true) ? 0 : 1;
    }

    public static void main(String[] args) throws Exception {
        System.exit(ToolRunner.run(new CategoryCount(), args));
    }
}
