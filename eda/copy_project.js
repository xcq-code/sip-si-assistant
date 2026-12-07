// 复制工程，返回新 UUID
const args = __CLI__.args || {};
await eda.dmt_Project.waitForReady(undefined, 20000).catch(() => false);
const before = (await eda.dmt_Project.getAllProjectsUuid(args.team)) || [];
const uuid = await eda.dmt_Project.copyProject(args.source, args.team, undefined, args.name);
await eda.dmt_Project.waitForReady(undefined, 30000).catch(() => false);
const after = (await eda.dmt_Project.getAllProjectsUuid(args.team)) || [];
return {
  uuid: uuid || null,
  before: before.length, after: after.length,
  added: after.filter(x => !before.includes(x)),
};
