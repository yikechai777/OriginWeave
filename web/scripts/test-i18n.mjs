import assert from "node:assert/strict";
import { endOfLifeLabel, supplyStepLabel, t } from "../lib/i18n.ts";

assert.equal(t("en", "consumer.materials"), "Material composition");
assert.equal(t("zh", "consumer.materials"), "材料成分");
assert.equal(t("de", "consumer.materials"), "Material composition");
assert.equal(t("zh", "consumer.madeIn", { country: "PT" }), "制造于 PT");
assert.equal(t("en", "consumer.madeIn", { country: "PT" }), "Made in PT");
assert.equal(t("zh", "credential.signed"), "供应商已签署");
assert.equal(t("zh", "consumer.credSigned"), "供应商声明已签署，且处于声明的有效期内。");
assert.equal(t("en", "consumer.credSigned"), "Supplier statement signed and within its stated validity period.");

assert.equal(endOfLifeLabel("zh", "recycle"), "回收");
assert.equal(endOfLifeLabel("en", "recycle"), "recycle");
assert.equal(endOfLifeLabel("zh", "unknown-option"), "unknown-option");
assert.equal(supplyStepLabel("zh", "cut-make-trim"), "裁剪缝制");
assert.equal(supplyStepLabel("zh", "dyeing"), "dyeing");

console.log("i18n checks passed");
