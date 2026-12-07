const pcbs = await eda.dmt_Pcb.getAllPcbsInfo();
const pcb = pcbs[0];
let tabId = await eda.dmt_EditorControl.openDocument(pcb.uuid);
await eda.dmt_EditorControl.waitForDocumentReady(tabId, 120000).catch(() => false);
await new Promise(r => eda.sys_Timer.setTimeoutTimer('t0', 600, r));

const snap = async () => {
  const ls = await eda.pcb_Layer.getAllLayers();
  const st = await eda.pcb_Layer.getStackup();
  return {
    copperInStack: st.layers.filter(l => l.kind === 'copper').length,
    innerIds: ls.filter(l => [15, 16, 17, 18].includes(l.id)).map(l => `${l.id}:${l.name}:${l.type}`),
    total: st.totalThickness,
  };
};

const before = await snap();
const ok4 = await eda.pcb_Layer.setTheNumberOfCopperLayers(4);
await new Promise(r => eda.sys_Timer.setTimeoutTimer('t1', 2000, r));
const after4 = await snap();

// 重新打开文档，排除缓存
await eda.dmt_EditorControl.closeDocument(tabId).catch(() => null);
await new Promise(r => eda.sys_Timer.setTimeoutTimer('t2', 800, r));
tabId = await eda.dmt_EditorControl.openDocument(pcb.uuid);
await eda.dmt_EditorControl.waitForDocumentReady(tabId, 120000).catch(() => false);
await new Promise(r => eda.sys_Timer.setTimeoutTimer('t3', 800, r));
const reopened = await snap();

// 还原
const ok2 = await eda.pcb_Layer.setTheNumberOfCopperLayers(2);
await new Promise(r => eda.sys_Timer.setTimeoutTimer('t4', 1500, r));
const restored = await snap();

return { ok4, ok2, before, after4, reopened, restored };
