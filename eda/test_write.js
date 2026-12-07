// 写回能力验证：2 层 → 4 层 → 立即还原为 2 层，只动层数不动走线
const pcbs = await eda.dmt_Pcb.getAllPcbsInfo();
const pcb = pcbs[0];
const tabId = await eda.dmt_EditorControl.openDocument(pcb.uuid);
await eda.dmt_EditorControl.waitForDocumentReady(tabId, 120000).catch(() => false);
await new Promise(r => eda.sys_Timer.setTimeoutTimer('w0', 600, r));

const before = await eda.pcb_Layer.getStackup();
const up = await eda.pcb_Layer.setTheNumberOfCopperLayers(4);
await new Promise(r => eda.sys_Timer.setTimeoutTimer('w1', 1000, r));
const mid = await eda.pcb_Layer.getStackup();
const back = await eda.pcb_Layer.setTheNumberOfCopperLayers(2);
await new Promise(r => eda.sys_Timer.setTimeoutTimer('w2', 1000, r));
const after = await eda.pcb_Layer.getStackup();

return {
  up, back,
  beforeLayers: before.layers.filter(l => l.kind === 'copper').length,
  midLayers: mid.layers.filter(l => l.kind === 'copper').length,
  midNames: mid.layers.filter(l => l.kind === 'copper').map(l => l.layerName),
  afterLayers: after.layers.filter(l => l.kind === 'copper').length,
  afterTotal: after.totalThickness,
};
