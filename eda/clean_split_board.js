// 验证板上不需要铺铜边框（平面用填充表达），全部删除后保存
const pcbs = await eda.dmt_Pcb.getAllPcbsInfo();
const pcb = pcbs[0];
const tabId = await eda.dmt_EditorControl.openDocument(pcb.uuid);
await eda.dmt_EditorControl.waitForDocumentReady(tabId, 120000).catch(() => false);
await new Promise(r => eda.sys_Timer.setTimeoutTimer('p11', 700, r));

const pours = await eda.pcb_PrimitivePour.getAll();
const ids = pours.map(p => p.primitiveId);
if (ids.length) await eda.pcb_PrimitivePour.delete(ids);
if (eda.pcb_Document && eda.pcb_Document.save) await eda.pcb_Document.save();
await new Promise(r => eda.sys_Timer.setTimeoutTimer('p11b', 900, r));
return { deleted: ids, poursLeft: (await eda.pcb_PrimitivePour.getAll()).length, fills: (await eda.pcb_PrimitiveFill.getAll()).length };
