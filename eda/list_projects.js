// 等登录态就绪后列工程
async function sleep(ms) { await new Promise(r => eda.sys_Timer.setTimeoutTimer('w', ms, r)); }

let teams = [];
for (let k = 0; k < 20 && teams.length === 0; k++) {
  try { teams = (await eda.dmt_Team.getAllTeamsInfo()) || []; } catch (e) { teams = []; }
  if (!teams.length) await sleep(1000);
}

const result = [];
for (const tm of teams) {
  let uuids = [];
  try { uuids = await eda.dmt_Project.getAllProjectsUuid(tm.uuid); } catch (e) {}
  const items = [];
  for (const u of uuids) {
    let info = null;
    try { info = await eda.dmt_Project.getProjectInfo(u); } catch (e) {}
    items.push({ uuid: u, name: info && (info.friendlyName || info.name) });
  }
  result.push({ team: tm.name, count: uuids.length, items });
}
return { teamCount: teams.length, result };
