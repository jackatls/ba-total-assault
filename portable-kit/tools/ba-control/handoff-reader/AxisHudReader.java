package com.jackatls.bavideototext;

import android.content.Context;
import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.io.PrintStream;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Base64;
import java.util.Deque;
import java.util.List;
import org.json.JSONArray;
import org.json.JSONObject;
import org.opencv.android.OpenCVLoader;
import org.opencv.core.Core;
import org.opencv.core.CvType;
import org.opencv.core.Mat;
import org.opencv.core.Rect;
import org.opencv.imgcodecs.Imgcodecs;
import org.opencv.imgproc.Imgproc;

/** Reads battle presence, two independent HP gauges and configured UI controls. */
public final class AxisHudReader implements AutoCloseable {
    private static final int SLOT_PIXELS = 24 * 32;
    private static final int TIMER_PIXELS = 64 * 16;
    private static final String[] LABELS = {
        "skip_offer", "skip_confirm", "pause_menu", "restart_confirm", "result_clear", "result_fail"
    };
    private final OrtModelBundle models;
    private final JSONObject profile;
    private final Deque<float[]> presence = new ArrayDeque<>();
    private final byte[] previousSlots = new byte[5 * SLOT_PIXELS];
    private final byte[] previousTimer = new byte[TIMER_PIXELS];
    private final List<Template> templates = new ArrayList<>();
    private final List<Mat> digitImages = new ArrayList<>();
    private boolean havePrevious;

    private record Template(String label, int[] box, Mat pixels, double minimum) {}

    private AxisHudReader(OrtModelBundle models, Path profilePath) throws Exception {
        this.models = models;
        profile = new JSONObject(Files.readString(profilePath));
        Path root = profilePath.toAbsolutePath().getParent();
        JSONObject entries = profile.optJSONObject("templates");
        if (entries != null) for (String label : LABELS) if (entries.has(label)) {
            JSONObject entry = entries.getJSONObject(label);
            Mat image = loadImage(root, entry.getString("image"));
            templates.add(new Template(label, box(entry.getJSONArray("roi")), image,
                                       entry.optDouble("minSimilarity", .97)));
        }
        JSONObject score = profile.optJSONObject("score");
        if (score != null) for (int i = 0; i < 10; i++)
            digitImages.add(loadImage(root, score.getJSONArray("digits").getString(i)));
    }

    private static Mat loadImage(Path root, String name) {
        Mat pixels = Imgcodecs.imread(root.resolve(name).normalize().toString(), Imgcodecs.IMREAD_COLOR);
        if (pixels.empty()) throw new IllegalArgumentException("Cannot read template " + name);
        return pixels;
    }

    private static int[] box(JSONArray a) {
        if (a.length() != 4) throw new IllegalArgumentException("Expected [left, top, right, bottom]");
        return new int[]{a.getInt(0), a.getInt(1), a.getInt(2), a.getInt(3)};
    }

    private static Mat region(Mat image, int[] b) {
        return image.submat(new Rect(b[0], b[1], b[2] - b[0], b[3] - b[1]));
    }

    private static double similarity(Mat scene, int[] b, Mat template) {
        Mat sample = region(scene, b);
        try {
            if (sample.rows() != template.rows() || sample.cols() != template.cols())
                throw new IllegalArgumentException("Template dimensions differ from ROI");
            return 1 - Core.norm(sample, template, Core.NORM_L1) / (255.0 * sample.total() * 3);
        } finally { sample.release(); }
    }

    private JSONObject result(Mat image, boolean clear, double confidence) {
        JSONObject result = new JSONObject().put("clear", clear).put("confidence", confidence);
        JSONObject score = profile.optJSONObject("score");
        if (score == null || !clear) return result;
        JSONArray boxes = score.getJSONArray("rois");
        long value = 0;
        for (int i = 0; i < boxes.length(); i++) {
            int digit = -1;
            double best = 0, second = 0;
            for (int j = 0; j < 10; j++) {
                double p = similarity(image, box(boxes.getJSONArray(i)), digitImages.get(j));
                if (p > best) {
                    second = best;
                    best = p;
                    digit = j;
                } else second = Math.max(second, p);
            }
            if (best < score.optDouble("minSimilarity", .97) || best - second < .015) return result;
            value = Math.addExact(Math.multiplyExact(value, 10), digit);
            confidence = Math.min(confidence, best);
        }
        return result.put("score", value).put("confidence", confidence);
    }

    private void delta(byte[] data, int offset, byte[] previous, int start, int length) {
        for (int i = 0; i < length; i++) {
            int pixel = data[offset + i] & 255;
            data[offset + length + i] = (byte)(havePrevious ? Math.abs(pixel - (previous[start+i] & 255)) : 0);
            previous[start+i] = (byte)pixel;
        }
    }

    private double battlePresence(YuvFrame frame, DesktopImageOps images, int[] timer, int[][] slotBoxes)
            throws Exception {
        byte[] slots = new byte[5 * 2 * SLOT_PIXELS], clock = new byte[2 * TIMER_PIXELS];
        float[] mask = new float[5];
        images.load(frame);
        for (int i = 0; i < slotBoxes.length; i++) {
            images.grayCrop(slots, i*2*SLOT_PIXELS, slotBoxes[i], 24, 32);
            delta(slots, i*2*SLOT_PIXELS, previousSlots, i*SLOT_PIXELS, SLOT_PIXELS);
            mask[i] = 1;
        }
        images.grayCrop(clock, 0, timer, 64, 16);
        delta(clock, 0, previousTimer, 0, TIMER_PIXELS);
        havePrevious = true;
        presence.addLast(models.binaryPresenceSpatial(slots, clock, mask, 1)[0]);
        if (presence.size() > 48) presence.removeFirst();
        int frames = presence.size(), row = 0;
        float[] features = new float[frames*64];
        for (float[] feature : presence) System.arraycopy(feature, 0, features, 64*row++, 64);
        var scores = models.binaryPresenceTemporal(features, frames);
        int[] path = BinaryPresenceDecoder.decode(scores.unary, scores.pair);
        double logit = scores.unary[frames-1][1] - scores.unary[frames-1][0];
        double probability = 1.0 / (1.0 + Math.exp(-logit));
        if (frames < 3 || (path[frames-1] == 1) != (probability >= .5)) return .5;
        return probability;
    }

    private JSONObject read(JSONObject input, DesktopImageOps images) throws Exception {
        long id = input.getLong("id");
        int width = input.getInt("width"), height = input.getInt("height");
        if (width != profile.getInt("width") || height != profile.getInt("height"))
            throw new IllegalArgumentException("Profile viewport differs from captured viewport");
        byte[] pixels = Base64.getDecoder().decode(input.getString("bgra"));
        if (pixels.length != Math.multiplyExact(Math.multiplyExact(width, height), 4))
            throw new IllegalArgumentException("Invalid BGRA frame");
        Mat bgra = new Mat(height, width, CvType.CV_8UC4), bgr = new Mat();
        try {
            bgra.put(0, 0, pixels);
            Imgproc.cvtColor(bgra, bgr, Imgproc.COLOR_BGRA2BGR);
            JSONObject output = new JSONObject().put("id", id);
            Template match = null;
            double best = 0, second = 0;
            for (Template template : templates) {
                double score = similarity(bgr, template.box, template.pixels);
                if (score < template.minimum) continue;
                if (score > best) {
                    second = best;
                    match = template;
                    best = score;
                } else second = Math.max(score, second);
            }
            if (match != null) {
                presence.clear();
                havePrevious = false;
                if (best-second < .02) return output.put("screen", "unknown").put("screenConfidence", 0);
                if (match.label.startsWith("result_")) return output.put("screen", "result")
                    .put("screenConfidence", best).put("result", result(bgr, match.label.equals("result_clear"), best));
                return output.put("screen", match.label).put("screenConfidence", best);
            }
            JSONArray slots = profile.getJSONArray("slots");
            if (slots.length() < 3 || slots.length() > 5) throw new IllegalArgumentException("Profile needs 3 to 5 slot ROIs");
            int[][] slotBoxes = new int[slots.length()][];
            for (int i = 0; i < slots.length(); i++) slotBoxes[i] = box(slots.getJSONArray(i));
            HudGeometry geometry = HudGeometry.resolve(width, height, slotBoxes);
            int[] timer = profile.has("timer") ? box(profile.getJSONArray("timer")) : geometry.timerDigits;
            int[] hp = profile.has("hp") ? box(profile.getJSONArray("hp")) : geometry.hpDigits;
            try (YuvFrame frame = new YuvFrame(bgr, 0)) {
                double battle = battlePresence(frame, images, timer, slotBoxes);
                if (battle < .5) return output.put("screen", "non_battle").put("screenConfidence", 1-battle);
                var time = TimerV10Decoder.decode(models.timerRead(TimerV10Decoder.captureBgr(
                    HpCurrentV3Decoder.capture(frame, timer), timer[2]-timer[0], timer[3]-timer[1])));
                if (time.text == null || !Float.isFinite(time.seconds))
                    return output.put("screen", "unknown").put("screenConfidence", 0);
                output.put("screen", "battle").put("screenConfidence", battle)
                    .put("timer", new JSONObject().put("remainingMs", Math.round(time.seconds*1000))
                         .put("confidence", time.confidence));
                if (input.optBoolean("readHp", true) && OptionalHudPolicy.validBox(hp, width, height) && battle >= .9) {
                    var display = HpCurrentV3Decoder.decode(HpCurrentV3Decoder.capture(frame, hp),
                                                          hp[2]-hp[0], hp[3]-hp[1], models);
                    int[] box = HpBarCountDecoder.region(hp, width, height);
                    var count = HpBarCountDecoder.decodeBatch(
                        new byte[][]{HpCurrentV3Decoder.capture(frame, box)}, new int[][]{box}, models)[0];
                    if (display.current != null) output.put("hp", new JSONObject()
                        .put("value", display.current).put("confidence", display.confidence).put("sampleId", id));
                    if (count.bars != null) output.put("hpBars", new JSONObject()
                        .put("value", count.bars).put("confidence", count.confidence).put("sampleId", id));
                }
                return output;
            }
        } finally { bgr.release(); bgra.release(); }
    }

    public static void main(String[] args) throws Exception {
        if (args.length != 4) throw new IllegalArgumentException("Usage: AxisHudReader models native data profile.json");
        PrintStream protocol = System.out;
        System.setOut(System.err);
        if (!OptionalHudPolicy.HP_ENABLED) throw new IllegalStateException("Build handoff with the HP reader enabled");
        Path models = Path.of(args[0]).toAbsolutePath().normalize();
        if (!models.getFileName().toString().equalsIgnoreCase("models"))
            throw new IllegalArgumentException("Expected the extracted handoff models directory");
        DesktopOrtExecution.prepare(Path.of(args[1]));
        OpenCVLoader.initLocal();
        Context context = new Context(models.getParent(), Path.of(args[2]).toAbsolutePath());
        try (OrtModelBundle bundle = new OrtModelBundle(context, (percent, label) -> {}, true);
             DesktopImageOps images = new DesktopImageOps();
             BufferedReader input = new BufferedReader(new InputStreamReader(System.in, StandardCharsets.UTF_8));
             AxisHudReader reader = new AxisHudReader(bundle, Path.of(args[3]))) {
            for (String line; (line = input.readLine()) != null;) {
                protocol.println(reader.read(new JSONObject(line), images));
                protocol.flush();
            }
        }
    }

    @Override public void close() {
        for (Template template : templates) template.pixels.release();
        for (Mat digit : digitImages) digit.release();
    }
}
