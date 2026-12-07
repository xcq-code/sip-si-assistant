// 闭环的"改"：按孔位清单在 PCB 上打缝合地孔，存盘，再回读核对
const args = __CLI__.args || {};
const vias = args.vias || [];
const VIA_TYPE_SUTURE = 2;

// 刚开的会话里工程要等一会儿才就绪，直接读会拿到空列表
let pcbs = [];
for (let i = 0; i < 30; i++) {
  pcbs = (await eda.dmt_Pcb.getAllPcbsInfo()) || [];
  if (pcbs.length) break;
  await eda.dmt_Project.waitForReady(undefined, 2000).catch(() => false);
  await new Promise(r => eda.sys_Timer.setTimeoutTimer('w' + i, 700, r));
}
if (!pcbs.length) throw new Error('工程未就绪：读不到 PCB 列表');

const pcb = args.pcbName ? pcbs.find(p => p.name === args.pcbName) : pcbs[0];
if (!pcb) throw new Error('找不到 PCB：' + JSON.stringify(pcbs.map(p => p.name)));

const tabId = await eda.dmt_EditorControl.openDocument(pcb.uuid);
await eda.dmt_EditorControl.waitForDocumentReady(tabId, 120000).catch(() => false);
await new Promise(r => eda.sys_Timer.setTimeoutTimer('via', 600, r));

const before = (await eda.pcb_PrimitiveVia.getAll()).length;
const made = [];
for (const v of vias) {
  const via = await eda.pcb_PrimitiveVia.create(
    v.net || 'GND', v.x, v.y, v.hole, v.d, args.viaType ?? VIA_TYPE_SUTURE);
  made.push({
    id: via.getState_PrimitiveId ? via.getState_PrimitiveId() : null,
    net: via.getState_Net ? via.getState_Net() : null,
    x: via.getState_X ? via.getState_X() : null,
    y: via.getState_Y ? via.getState_Y() : null,
  });
}
const after = (await eda.pcb_PrimitiveVia.getAll()).length;
if (args.save !== false) await eda.pcb_Document.save();
await new Promise(r => eda.sys_Timer.setTimeoutTimer('save', 900, r));

return { pcb: pcb.name, before, after, added: after - before, made: made.slice(0, 3) };
