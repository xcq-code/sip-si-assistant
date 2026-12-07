const pcbs = await eda.dmt_Pcb.getAllPcbsInfo();
const pcb = pcbs[0];
const tabId = await eda.dmt_EditorControl.openDocument(pcb.uuid);
await eda.dmt_EditorControl.waitForDocumentReady(tabId, 120000).catch(() => false);
await new Promise(r => eda.sys_Timer.setTimeoutTimer('w0', 600, r));

const signalCount = async () => (await eda.pcb_Layer.getAllLayers()).filter(l => l.type === 'SIGNAL').length;
const b1 = await signalCount();
const bStack = (await eda.pcb_Layer.getStackup()).layers.filter(l => l.kind === 'copper').length;

const up = await eda.pcb_Layer.setTheNumberOfCopperLayers(4);
await new Promise(r => eda.sys_Timer.setTimeoutTimer('w1', 1500, r));
const a1 = await signalCount();
const aStack = (await eda.pcb_Layer.getStackup()).layers.filter(l => l.kind === 'copper').length;

const back = await eda.pcb_Layer.setTheNumberOfCopperLayers(2);
await new Promise(r => eda.sys_Timer.setTimeoutTimer('w2', 1500, r));
const c1 = await signalCount();

// 把真实叠层存成 JSON，供 Python 侧做一致性校验
const st = await eda.pcb_Layer.getStackup();
await eda.sys_FileSystem.saveFileToFileSystem(
  'C:/Users/admin/Doubao/chats/2026-12-05/new-chat/stackup-planner/out/project_stackup.json',
  new Blob([JSON.stringify({ pcb: pcb.name, ...st }, null, 2)], { type: 'application/json' })
);

return { up, back, signalBefore: b1, signalAfterSet4: a1, signalAfterRestore: c1,
         stackBefore: bStack, stackAfterSet4: aStack };
