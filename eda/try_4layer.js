// 重试层数写回，并逐步取证据
const pcbs = await eda.dmt_Pcb.getAllPcbsInfo();
const pcb = pcbs[0];
const tabId = await eda.dmt_EditorControl.openDocument(pcb.uuid);
await eda.dmt_EditorControl.waitForDocumentReady(tabId, 120000).catch(() => false);
await new Promise(r => eda.sys_Timer.setTimeoutTimer('L1', 800, r));

const before = (await eda.pcb_Layer.getAllLayers()).map(l => ({ id: l.id, name: l.name, type: l.type }));
const stBefore = await eda.pcb_Layer.getStackup();

const ok = await eda.pcb_Layer.setTheNumberOfCopperLayers(4);
await new Promise(r => eda.sys_Timer.setTimeoutTimer('L2', 1500, r));

const after = (await eda.pcb_Layer.getAllLayers()).map(l => ({ id: l.id, name: l.name, type: l.type }));
const stAfter = await eda.pcb_Layer.getStackup();

return {
  ok,
  beforeCount: before.length,
  before,
  afterCount: after.length,
  after,
  stackBefore: stBefore && stBefore.layers ? stBefore.layers.length : stBefore,
  stackAfter: stAfter && stAfter.layers ? stAfter.layers.length : stAfter,
  stackAfterDetail: stAfter,
};
