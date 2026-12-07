// 按器件导出引脚（焊盘本身不带父器件 id，必须从器件侧取）
const arg = __CLI__.args || {};
const outPath = arg.out;
const minPads = arg.minPads || 49;

let step = 'comps';
try {
  const comps = await eda.pcb_PrimitiveComponent.getAll();
  const call = (o, n) => { try { return typeof o[n] === 'function' ? o[n]() : null; } catch (e) { return null; } };

  const out = [];
  step = 'pins';
  for (const c of comps) {
    const pins = (await c.getAllPins().catch(() => null)) || [];
    if (pins.length < minPads) continue;
    const pl = pins.map(p => ({
      x: call(p, 'getState_X'), y: call(p, 'getState_Y'),
      layer: call(p, 'getState_Layer'), net: call(p, 'getState_Net') || '',
      num: call(p, 'getState_PadNumber') || '',
      shape: (call(p, 'getState_Pad') || [])[0] || '',
      pw: Number((call(p, 'getState_Pad') || [])[1]) || null,
      ph: Number((call(p, 'getState_Pad') || [])[2]) || null,
    }));
    let fp = call(c, 'getState_Footprint');
    if (fp && typeof fp === 'object') fp = fp.name || fp.title || null;
    out.push({
      id: call(c, 'getState_PrimitiveId'),
      designator: call(c, 'getState_Designator') || '',
      name: call(c, 'getState_Name') || '',
      footprint: fp || '',
      x: call(c, 'getState_X'), y: call(c, 'getState_Y'),
      rotation: call(c, 'getState_Rotation'),
      n: pins.length, pads: pl,
    });
  }
  out.sort((a, b) => b.n - a.n);

  const data = { bigParts: out.slice(0, 40), comps: comps.length };
  await eda.sys_FileSystem.saveFileToFileSystem(
    outPath, new Blob([JSON.stringify(data)], { type: 'application/json' }));

  return { ok: true, comps: comps.length, big: out.length,
           top: out.slice(0, 8).map(o => ({ d: o.designator, n: o.n, f: o.footprint, nm: o.name })),
           out: outPath };
} catch (e) {
  return { ok: false, step, err: String(e && e.message || e) };
}
