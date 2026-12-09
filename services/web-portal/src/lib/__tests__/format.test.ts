import { describe, expect, it } from "vitest";

import { calculatePue, estimateAwsSavings, formatBytes, formatIdr } from "../format";

describe("format & Lab SKJ math helpers", () => {
  it("formats IDR cleanly", () => {
    expect(formatIdr(110_000)).toContain("110.000");
  });

  it("formats byte sizes across units", () => {
    expect(formatBytes(0)).toBe("0 B");
    expect(formatBytes(1024 * 1024)).toBe("1.00 MB");
    expect(formatBytes(15 * 1024 * 1024 * 1024)).toBe("15.00 GB");
  });

  it("computes PUE baseline (1.70) and optimized target (<= 1.50)", () => {
    const baseline = calculatePue(1150, 800);
    expect(baseline.pue).toBe(1.7);
    expect(baseline.withinTarget).toBe(false);

    const optimized = calculatePue(1150, 550);
    expect(optimized.pue).toBe(1.48);
    expect(optimized.withinTarget).toBe(true);
  });

  it("calculates >90% monthly savings vs AWS S3 Singapore with 1x egress", () => {
    const result = estimateAwsSavings(1, 1);
    expect(result.monggoIdr).toBe(100_000);
    expect(result.awsTotalIdr).toBe(1_840_000);
    expect(result.savingsPercent).toBeGreaterThan(90);
  });
});
