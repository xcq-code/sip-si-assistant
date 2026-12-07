// 回滚演示：删掉指定网络的所有过孔（用来把验证板恢复成"补孔前"）
const args = __CLI__.args || {};
const nets = (args.nets || []).map(s => s.toUpperCase());

let pcbs = [];
for (let i = 0; i < 30; i++) {
  pcbs = (await eda.dmt_Pcb.getAllPcbsInfo()) || [];
  if (pcbs.length) break;
  await eda.dmt_Project.waitForReady(undefined, 2000).catch(() => false);
  await new Promise(r => eda.sys_Timer.setTimeoutTimer('w' + i, 700, r));
}
if (!pcbs.length) throw new Error('工程未就绪：读不到 PCB 列表');
const pcb = args.pcbName ? pcbs.find(p => p.name === args.pcbName) : pcbs[0];
const tabId = await eda.dmt_EditorControl.openDocument(pcb.uuid);
await eda.dmt_EditorControl.waitForDocumentReady(tabId, 120000).catch(() => false);
await new Promise(r => eda.sys_Timer.setTimeoutTimer('dv', 600, r));

const all = await eda.pcb_PrimitiveVia.getAll();
const hit = all.filter(v => nets.includes((v.net || '').toUpperCase()));
const deleted = hit.length ? await eda.pcb_PrimitiveVia.delete(hit.map(v => v.getState_PrimitiveId())) : false;
if (args.save !== false) await eda.pcb_Document.save();
return { pcb: pcb.name, before: all.length, matched: hit.length, deleted,
         after: (await eda.pcb_PrimitiveVia.getAll()).length };
