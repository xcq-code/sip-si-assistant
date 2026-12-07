// 把某个网络的走线全部改成指定线宽，并保存。用来做"给出建议 → 真的改进工程"的闭环。
const arg = __CLI__.args || {};
const net = arg.net;
const width = Number(arg.width);     // mil
const dry = !!arg.dry;

try {
  let pcbs = [];
  for (let i = 0; i < 30; i++) {
    pcbs = (await eda.dmt_Pcb.getAllPcbsInfo()) || [];
    if (pcbs.length) break;
    await new Promise(r => eda.sys_Timer.setTimeoutTimer('p' + i, 800, r));
  }
  if (pcbs.length) {
    try {
      const t = await eda.dmt_EditorControl.openDocument(pcbs[0].uuid);
      await eda.dmt_EditorControl.waitForDocumentReady(t, 60000).catch(() => false);
    } catch (e) {}
    await new Promise(r => eda.sys_Timer.setTimeoutTimer('rd', 1200, r));
  }
  let all = null;
  for (let i = 0; i < 40; i++) {
    try { all = await eda.pcb_PrimitiveLine.getAll(); } catch (e) { all = null; }
    if (all && all.length) break;
    await new Promise(r => eda.sys_Timer.setTimeoutTimer('w' + i, 800, r));
  }
  if (!all || !all.length) return { ok: false, msg: 'document not ready' };
  const lines = all.filter(l => l.getState_Net() === net);
  if (!lines.length) return { ok: false, msg: 'net not found', net };

  const before = {};
  const ids = [];
  for (const l of lines) {
    const w = l.getState_LineWidth();
    before[w] = (before[w] || 0) + 1;
    ids.push(l.getState_PrimitiveId());
  }
  if (dry) return { ok: true, dry: true, net, n: lines.length, widths: before };

  for (const id of ids) await eda.pcb_PrimitiveLine.modify(id, { lineWidth: width });
  await eda.pcb_Document.save();

  // 复核：重新取一遍
  const after = {};
  const again = (await eda.pcb_PrimitiveLine.getAll()).filter(l => l.getState_Net() === net);
  for (const l of again) {
    const w = l.getState_LineWidth();
    after[w] = (after[w] || 0) + 1;
  }
  return { ok: true, net, n: lines.length, target: width, before, after,
           changed: Object.keys(after).length === 1 && Number(Object.keys(after)[0]) === width };
} catch (e) {
  return { ok: false, err: String(e && e.message || e) };
}
