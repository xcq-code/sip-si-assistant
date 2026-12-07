const pads = await eda.pcb_PrimitivePad.getAll();
const comps = await eda.pcb_PrimitiveComponent.getAll();
const names = (o) => {
  const s = new Set();
  let p = Object.getPrototypeOf(o);
  let guard = 0;
  while (p && guard++ < 6) { Object.getOwnPropertyNames(p).forEach(n => s.add(n)); p = Object.getPrototypeOf(p); }
  return Array.from(s).filter(n => n.startsWith('get') || n.startsWith('set')).slice(0, 60);
};
return { padNames: names(pads[0]), compNames: names(comps[0]),
         pad0: { keys: Object.keys(pads[0]).slice(0, 20) } };
