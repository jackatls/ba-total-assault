'use strict';

const confidence = n => Number.isFinite(n) && n >= 0 && n <= 1;
const frame = n => Number.isSafeInteger(n) && n >= 0;

function pendingCalibration() {
  return {schemaVersion: 1, metric: 'both', rules: [], status: 'needs-paired-calibration',
    recoverable: ['late_cast', 'unconfirmed_target_screen', 'result_below_goal']};
}

function validateRules(doc) {
  if (doc?.schemaVersion !== 1 || !Array.isArray(doc.rules)) throw Error('INVALID_RESTART_RULES');
  const ids = new Set();
  for (const rule of doc.rules) {
    const {id, fromFrame, toFrame, maxReading, metric, confirmSamples = 3, margin = 0,
      minConfidence = .95, afterInputs = 0, bossKey} = rule;
    if (typeof id !== 'string' || !id || ids.has(id) || !['hp', 'hp-bars', 'both'].includes(metric) ||
        ![fromFrame, toFrame, maxReading, margin, afterInputs].every(frame) ||
        (metric === 'both' && ![rule.maxHp, rule.hpMargin ?? 0].every(frame)) ||
        fromFrame > toFrame || !confidence(minConfidence) ||
        !Number.isInteger(confirmSamples) || confirmSamples < 2 || confirmSamples > 20 ||
        (bossKey !== undefined && (typeof bossKey !== 'string' || !bossKey))) throw Error('INVALID_RESTART_RULE');
    ids.add(id);
  }
}

class HpRestart {
  constructor(document) {
    validateRules(document);
    this.rules = document.rules;
    this.reset();
  }

  reset() {
    this.evidence = new Map();
    this.lastSample = -1;
  }

  observe(sample, logicFrame, dispatched) {
    // A cached reader result cannot turn one OCR error into several votes.
    if (!frame(sample?.id) || sample.id <= this.lastSample) return null;
    this.lastSample = sample.id;
    for (const rule of this.rules) {
      const hp = rule.metric === 'hp' ? sample.hp : sample.hpBars;
      const exceeds = (readout, threshold, margin = 0) =>
        frame(readout?.value) && readout.sampleId === sample.id && confidence(readout.confidence) &&
        readout.confidence >= (rule.minConfidence ?? .95) && readout.value - margin > threshold;
      if (sample.screen !== 'battle' || !frame(logicFrame) ||
          logicFrame < rule.fromFrame || logicFrame > rule.toFrame ||
          dispatched < (rule.afterInputs ?? 0) ||
          (rule.bossKey !== undefined && rule.bossKey !== sample.bossKey) ||
          !exceeds(hp, rule.maxReading, rule.margin) ||
          (rule.metric === 'both' && !exceeds(sample.hp, rule.maxHp, rule.hpMargin))) {
        this.evidence.delete(rule.id);
        continue;
      }
      const evidence = this.evidence.get(rule.id) ?? [];
      evidence.push({id: sample.id, logicFrame, reading: hp.value,
        ...(rule.metric === 'both' ? {hp: sample.hp.value} : {}), confidence: hp.confidence});
      this.evidence.set(rule.id, evidence);
      if (evidence.length >= (rule.confirmSamples ?? 3)) return {rule: rule.id, evidence};
    }
    return null;
  }
}

module.exports = {HpRestart, validateRules, pendingCalibration};
