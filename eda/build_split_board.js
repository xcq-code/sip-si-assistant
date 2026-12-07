// 构造跨分割验证场景
const pcbs = await eda.dmt_Pcb.getAllPcbsInfo();
const pcb = pcbs[0];
const tabId = await eda.dmt_EditorControl.openDocument(pcb.uuid);
await eda.dmt_EditorControl.waitForDocumentReady(tabId, 120000).catch(() => false);
await new Promise(r => eda.sys_Timer.setTimeoutTimer('p8', 700, r));

// 1. 清掉测试填充
const old = await eda.pcb_PrimitiveFill.getAll();
if (old.length) await eda.pcb_PrimitiveFill.delete(old.map(f => f.primitiveId));

// 2. 两块 GND 铜（底层），中间留 200mil 槽
async function copper(x, y, w, h, net, layer) {
  const poly = eda.pcb_MathPolygon.createPolygon(['R', x, y, w, h, 0, 0]);
  const pl = await eda.pcb_PrimitivePolyline.create(net, layer, poly, 0, false);
  const fill = await pl.convertToFill();
  return fill && (fill.primitiveId || fill.id);
}
const leftId = await copper(100, -1500, 950, 1200, 'GND', 2);
const rightId = await copper(1250, -1500, 1150, 1200, 'GND', 2);

// 3. 顶层：一条跨槽信号（OUT），一条不跨槽对照（VCC）
const cross = await eda.pcb_PrimitiveLine.create('OUT', 1, 350, -900, 2050, -900, 10, false);
const ctrl = await eda.pcb_PrimitiveLine.create('VCC', 1, 350, -1300, 350, -500, 10, false);

await eda.dmt_Pcb.save();
await new Promise(r => eda.sys_Timer.setTimeoutTimer('p8b', 1200, r));

const fills = await eda.pcb_PrimitiveFill.getAll();
const lines = await eda.pcb_PrimitiveLine.getAll();
return {
  leftId, rightId,
  crossId: cross && (cross.primitiveId || cross.id),
  ctrlId: ctrl && (ctrl.primitiveId || ctrl.id),
  fills: fills.map(f => ({ id: f.primitiveId, net: f.net, layer: f.layer, src: (f.complexPolygon || f.polygon).getSource() })),
  lineCount: lines.length,
};
