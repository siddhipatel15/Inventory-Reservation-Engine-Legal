import { describe, expect, it } from "vitest";
import en from "../src/locales/en/translation.json";
import hi from "../src/locales/hi/translation.json";
import gu from "../src/locales/gu/translation.json";

function flattenKeys(obj: Record<string, unknown>, prefix = ""): string[] {
  return Object.entries(obj).flatMap(([k, v]) => {
    const key = prefix ? `${prefix}.${k}` : k;
    if (v && typeof v === "object" && !Array.isArray(v)) {
      return flattenKeys(v as Record<string, unknown>, key);
    }
    return [key];
  });
}

describe("frontend localization catalog parity", () => {
  it("keeps identical keys across en, hi, and gu", () => {
    const enKeys = flattenKeys(en).sort();
    expect(flattenKeys(hi).sort()).toEqual(enKeys);
    expect(flattenKeys(gu).sort()).toEqual(enKeys);
  });
});
