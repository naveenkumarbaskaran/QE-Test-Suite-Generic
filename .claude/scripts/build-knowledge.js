#!/usr/bin/env node
/**
 * build-knowledge.js — crawl key Documentation Portal pages and save content
 *                      to a local knowledge cache as markdown files.
 *
 * Usage: node build-knowledge.js [--topic <topic>]
 *   --topic maintenance-process   (default: all topics)
 *   --topic order-types
 *   --topic apps
 *   --topic all
 *
 * Output: ../.claude/knowledge/sap-docs/<topic>.md
 */

const fs   = require('fs');
const path = require('path');
const { launchBrowser, withPage, filterNoise, NAV_OPTS } = require('./utils');

const OUT_DIR = path.resolve(__dirname, '../knowledge/sap-docs');

// Topics to crawl: { filename, title, pages: [{title, url}] }
const TOPICS = {
  'maintenance-process': {
    file: 'maintenance-process.md',
    title: 'Maintenance Process & 9 Phases',
    pages: [
      { title: 'Maintenance Process Overview', url: `${BASE}/cb2e1f231724477bbbab7a1a71a1fe64.html` },
      { title: 'Maintenance Process Phases', url: `${BASE}/57372b93c62943718032b05fe5551733.html` },
      { title: 'Phase 1: Initiation', url: `${BASE}/bbb76b340ae246c29edd2d3bff1b30c6.html` },
      { title: 'Phase 2: Screening', url: `${BASE}/8f3d3015d067495cafdf331ae94a7769.html` },
      { title: 'Phase 3: Planning', url: `${BASE}/e6094afed75b4840afb6f3f7828cd25b.html` },
      { title: 'Phase 4: Approval', url: `${BASE}/cfefce38be8847099ae109944f8a8295.html` },
      { title: 'Phase 5: Preparation', url: `${BASE}/2d5abd04981a4c44bd137bb8d7c3f749.html` },
      { title: 'Phase 6: Scheduling', url: `${BASE}/1ffad6fc878e42acb4e2cfd36382b511.html` },
      { title: 'Phase 7: Execution', url: `${BASE}/99141643961a4129b6f25124b84bd773.html` },
      { title: 'Phase 8: Post Execution', url: `${BASE}/430197f36324453e934bd688a0a19f66.html` },
      { title: 'Phase 9: Completion', url: `${BASE}/4dae8b4a5afc4f9090dba4f1465bb191.html` },
      { title: 'Phase Control Codes', url: `${BASE}/0e315ff298fb4d72bc5e6ef607db7c99.html` },
      { title: 'Overview: Reactive Maintenance Process', url: `${BASE}/7adc75d41b3149a694f8d0ca8dea820c.html` },
    ]
  },
  'order-types': {
    file: 'order-types.md',
    title: 'Maintenance Order Types',
    pages: [
      { title: 'Maintenance Order', url: `${BASE}/ff951ebb44664d87b2a8db9290a41dc2.html` },
      { title: 'Maintenance Order Types', url: `${BASE}/5fbd47786341411992fc9915284da2b2.html` },
      { title: 'Reactive Maintenance', url: `${BASE}/6bc4695243244942a63563ed3e26db3c.html` },
      { title: 'Reactive Maintenance: Minor Work', url: `${BASE}/64c1c8422a184a47b9a8e20bf1ad6f62.html` },
      { title: 'Reactive Maintenance: Emergency Work', url: `${BASE}/e69f5f53c6bc4660b2bd6eb7d4edfaa5.html` },
      { title: 'Proactive Maintenance', url: `${BASE}/fd56a9b474bc405bbb9fcc20431e6604.html` },
      { title: 'Improvement Maintenance', url: `${BASE}/a40cb05a2e8342139d1553de63948562.html` },
      { title: 'Operational Maintenance', url: `${BASE}/58539b4127734e5f9bf136ea35b5f23d.html` },
      { title: 'Overhead Maintenance', url: `${BASE}/82a4ce753d3242c19ec332e3d1d0d59b.html` },
      { title: 'Processing Contexts', url: `${BASE}/ad8b0b784ac946fca9c0f3d19fdf2024.html` },
      { title: 'Do Not Release Immediately', url: `${BASE}/835ffa75311a473396f6a01f3a2f6996.html` },
      { title: 'Creating a Maintenance Order', url: `${BASE}/69c7a96cc0ee422c851d48dcef2be3c3.html` },
      { title: 'Creating a Reactive Maintenance Order', url: `${BASE}/dba8cebe73414b0d8dd95446a544ba2e.html` },
      { title: 'Maintenance Order Status and Phase Control', url: `${BASE}/e8d12d9434864be3b3f76d201479867f.html` },
    ]
  },
  'notifications': {
    file: 'notifications.md',
    title: 'Maintenance Notifications',
    pages: [
      { title: 'Maintenance Notification', url: `${BASE}/d0b1de65f2654a3b997294de9ff07264.html` },
      { title: 'Notification Processing Context', url: `${BASE}/c9e3772f8ded4db4b91c14ce72bf57c3.html` },
      { title: 'Mass Editing of Notifications', url: `${BASE}/a35d674082674d16949110cb913d85ef.html` },
      { title: 'Feature Comparison for Maintenance Notification Apps', url: `${BASE}/8158c0615b4b45d4ace64b934b80ef83.html` },
      { title: 'FAQs - Maintenance Request', url: `${BASE}/27db6e8b4a9a49789c4b412c00b3bc97.html` },
    ]
  },
  'master-data': {
    file: 'master-data.md',
    title: 'Maintenance Master Data',
    pages: [
      { title: 'Technical Objects', url: `${BASE}/5f293f33b16b40b381d6d09063887c15.html` },
      { title: 'Functional Location', url: `${BASE}/6004e50b21d34a2088dddfd9b7f484b0.html` },
      { title: 'Equipment', url: `${BASE}/1797d08b0c71456398cb6224ff257378.html` },
      { title: 'Measuring Point', url: `${BASE}/a95c559acb934444b369e31308fef53d.html` },
      { title: 'Maintenance Plan', url: `${BASE}/6b9b8f0d7ddc4aaf9273b2575c7c0280.html` },
      { title: 'Maintenance Task List', url: `${BASE}/bb0b6518381244ebbc22615ca75fddb8.html` },
      { title: 'Work Center', url: `${BASE}/fd41a58c8a1549dd8b7d803ce632ee08.html` },
    ]
  },
  'apps': {
    file: 'apps.md',
    title: 'Applications for Order Management',
    pages: [
      // Overviews
      { title: 'Apps for Maintenance Management', url: `${BASE}/6d0f3f66c874469497a3e05df2fe352a.html` },
      { title: 'Overview: Apps for Individual Business Objects', url: `${BASE}/c87b5d853a3c4638837911682d534b91.html` },
      { title: 'Overview: Apps for Master Data', url: `${BASE}/b54a80376bb241aba084f6e3aa30e21e.html` },
      { title: 'Overview: Apps for Maintenance Plans', url: `${BASE}/27879cbfce49491b8dcae0fc607563a5.html` },
      { title: 'Overview: Apps for Maintenance Items', url: `${BASE}/bfbf4a29d2774edbad0a412d27a727c9.html` },
      { title: 'Overview: Apps for Maintenance Notifications', url: `${BASE}/47d3964b9f564973a3c79724c92c4164.html` },
      { title: 'Overview: Apps for Maintenance Orders', url: `${BASE}/e8652a0c8733427d9cf120b60467f3b8.html` },
      { title: 'Overview: Apps for Maintenance Task Lists', url: `${BASE}/9810fbf4ab924f0ea9805b096a3e611c.html` },
      // Master Data Apps
      { title: 'Asset Overview', url: `${BASE}/e967ad67b57b499f8c41b8039f9b4c8e.html` },
      { title: 'Display Technical Object', url: `${BASE}/232c4c5761120722e10000000a44147b.html` },
      { title: 'Process Technical Object', url: `${BASE}/f51855577f490322e10000000a44147b.html` },
      { title: 'Find Technical Object', url: `${BASE}/4dd5a057b76f9f2de10000000a44147b.html` },
      { title: 'Technical Object Breakdowns', url: `${BASE}/26ffbe0266bb4df3bd4d172a837af583.html` },
      { title: 'Technical Object Damages', url: `${BASE}/4c2ed6693dd24ab18615a61632a24b2b.html` },
      { title: 'Manage Technical Object BOMs', url: `${BASE}/dca59ecfc18a4df89a6841976ddb2ca1.html` },
      { title: 'Display Measuring Point', url: `${BASE}/5c284d57001c0922e10000000a44147b.html` },
      { title: 'Process Measuring Point', url: `${BASE}/574373c25fed3bdde10000000a42189c.html` },
      { title: 'Process Measurement Document', url: `${BASE}/574372835fed3bdde10000000a42189c.html` },
      { title: 'Display Serial Numbers', url: `${BASE}/3c326c24f18341829fbf97c0e9eb514e.html` },
      { title: 'Manage Material Serial Numbers', url: `${BASE}/03afe500cc8e48ceaae016a216143e52.html` },
      { title: 'Manage Recipient Locations', url: `${BASE}/ec27fd7976364212b6a08222547b31a7.html` },
      { title: 'Manage Master Warranty', url: `${BASE}/9f66e3b53f55408b9abca746cb0f9048.html` },
      // Maintenance Plan Apps
      { title: 'Display Maintenance Plan', url: `${BASE}/a5e86857730e682be10000000a441470.html` },
      { title: 'Process Maintenance Plan', url: `${BASE}/c9e96857730e682be10000000a441470.html` },
      { title: 'Manage Maintenance Plans', url: `${BASE}/f0e9632b0e654fbeae597bad6abb823c.html` },
      { title: 'Maintenance Plan Scheduling Overview', url: `${BASE}/2a63f2a0afc24eef88a9b8f86027dc6a.html` },
      { title: 'Mass Schedule Maintenance Plans', url: `${BASE}/12f60922946c4ec49807c81ad93d5ba4.html` },
      { title: 'Display Maintenance Item', url: `${BASE}/e4316957ae1f0950e10000000a441470.html` },
      { title: 'Manage Maintenance Items', url: `${BASE}/6da7a4386b3e46dc83f30192b5fdd681.html` },
      // Task List Apps
      { title: 'Display Task List', url: `${BASE}/ce2f70571ada0222e10000000a44147b.html` },
      { title: 'Process Task List', url: `${BASE}/25f1705780175c08e10000000a441470.html` },
      { title: 'Find Maintenance Task List', url: `${BASE}/afaeb21882644c3298a407b37bc9d862.html` },
      { title: 'Find Maintenance Task List and Operation', url: `${BASE}/574ee98a6aea4f1fbc0b049afb19e1c8.html` },
      // Notification Apps
      { title: 'Request Maintenance', url: `${BASE}/bc45025843dd2160e10000000a44147b.html` },
      { title: 'Create Maintenance Request (Old Version)', url: `${BASE}/78732361f0b94fe1b1711632af4362b3.html` },
      { title: 'My Maintenance Requests (Old Version)', url: `${BASE}/31d138ee17ec4bc689e2253bada4280a.html` },
      { title: 'Screen Maintenance Requests (Old Version)', url: `${BASE}/5ae0d3b492dc4df3a0eb1b8cad02cda3.html` },
      { title: 'Report and Repair Malfunction', url: `${BASE}/13b3075824570746e10000000a441470.html` },
      { title: 'Process Maintenance Notification', url: `${BASE}/a00b27576304dd7ae10000000a4450e5.html` },
      { title: 'Find Maintenance Notification', url: `${BASE}/e994a057b4010322e10000000a44147b.html` },
      { title: 'Display Maintenance Notifications', url: `${BASE}/3d4f87b564134a4c8f42b66bd75beb97.html` },
      { title: 'Manage Maintenance Notifications (New Version)', url: `${BASE}/a6470a20e20740c2b6fab1d7c59b4e2d.html` },
      { title: 'Schedule Output for Maintenance Notifications', url: `${BASE}/3c9fb7f4a2474ff0858a8fba771dd4cd.html` },
      // Order Apps
      { title: 'Maintenance Planning Overview', url: `${BASE}/17248e4667fb433a9c3f944000fada3f.html` },
      { title: 'Manage Maintenance Notifications and Orders', url: `${BASE}/d8a94ddd0c514780a9836aa04524f96f.html` },
      { title: 'Display Maintenance Order', url: `${BASE}/fd1d4c5709100322e10000000a44147b.html` },
      { title: 'Process Maintenance Order', url: `${BASE}/a30f265788fcbb61e10000000a4450e5.html` },
      { title: 'Find Maintenance Orders', url: `${BASE}/46d4a057b76f9f2de10000000a44147b.html` },
      { title: 'Find Maintenance Orders and Operations', url: `${BASE}/f3d4a057b76f9f2de10000000a44147b.html` },
      { title: 'Set Order Status to Closed', url: `${BASE}/baa8d6520c794a4ee10000000a423f68.html` },
      { title: 'Mass Editing of Maintenance Orders', url: `${BASE}/a3c89b983e3c40ae87d0a7c7f17c39b5.html` },
      { title: 'Mass Editing of Operations', url: `${BASE}/dbe56875fefe4e4682263dc211965c5e.html` },
      { title: 'Manage Maintenance Planning Buckets', url: `${BASE}/0f0d90962fc744f3b994de257598edd9.html` },
      { title: 'Manage Maintenance Backlog', url: `${BASE}/02eb6fdf89c147d7a51252c4b672bc6b.html` },
      { title: 'Maintenance Backlog Overview', url: `${BASE}/2bde7398f9074619a9ffb467c13785f4.html` },
      { title: 'Manage Components and Services', url: `${BASE}/32ce13bfe6734d69acd7e8135130882a.html` },
      { title: 'Schedule Material Availability Check', url: `${BASE}/756fca81b45b4477a5f2060d36e4edde.html` },
      { title: 'Perform Maintenance Jobs', url: `${BASE}/3da57072a73444f18b5ad8785bc2900e.html` },
      { title: 'Find Maintenance Order Confirmation', url: `${BASE}/cfd3a057b76f9f2de10000000a44147b.html` },
      { title: 'Create Mass Time Confirmations', url: `${BASE}/746fa15a561e458f8c5007b0b3660fc6.html` },
      { title: 'Actual Cost Analysis', url: `${BASE}/9a423967879e4b99bf8a55b0719370b9.html` },
      { title: 'Maintenance Order Costs', url: `${BASE}/aad91f8ba39247538ba1117b7de89347.html` },
      { title: 'Manage Work Packs', url: `${BASE}/559d1920570c4d408e5d14084954bd69.html` },
      { title: 'Schedule Output for Maintenance Orders', url: `${BASE}/99951566befc4b048ee0da7d2cb4ff37.html` },
      { title: 'Schedule Output for Maintenance Job Packs', url: `${BASE}/3dc506a1ae164b2e946079c60388a3d3.html` },
      { title: 'Procurement for Maintenance Planner (Purchase Requisition)', url: `${BASE}/07899ae25f1c4c5bbc6a7b93a48fd041.html` },
      { title: 'Procurement for Maintenance Planner (Purchase Order)', url: `${BASE}/c49240406e974ddf86f5cda76e3672ed.html` },
      { title: 'Manage Workflows for Maintenance Orders', url: `${BASE}/267466803689451db11352ede0add4b7.html` },
      { title: 'Manage Teams and Responsibilities', url: `${BASE}/4bda5d66c43449739a20e4f68c6302f8.html` },
      { title: 'My Inbox', url: `${BASE}/6bb224681c8641d5b46e165711900e6e.html` },
      // Resource Scheduling Apps
      { title: 'Apps for Resource Scheduling', url: `${BASE}/0e81745802df0766e10000000a4450e5.html` },
      { title: 'Manage Work Center Utilization', url: `${BASE}/573193bad581060fe10000000a42189c.html` },
      { title: 'Maintenance Scheduling Board', url: `${BASE}/03f2d1580255033be10000000a4450e5.html` },
      { title: 'Manage Schedules', url: `${BASE}/b2800e0b1d114308ad6e8e959ad2f476.html` },
      { title: 'Assign Maintenance Order Operations', url: `${BASE}/8502afe99f714fde977d8344c340b34f.html` },
      { title: 'Manage Maintenance Schedule for Assets', url: `${BASE}/74a817a23c8a436697b0a3ddd60d6584.html` },
      // Permit to Work Apps
      { title: 'Manage Work Permits', url: `${BASE}/b67b6181e752407694b6bcb7ca331ac9.html` },
      { title: 'Manage Work Permit Templates', url: `${BASE}/1e24d7e04f9542d0a2bea8325cb32c47.html` },
      // Mobile & Other
      { title: 'Mobile Admin Monitoring', url: `${BASE}/8b789770a02c4f2a92a2e36db8d54e31.html` },
      { title: 'Manage Dynamic Forms', url: `${BASE}/e9295c9c882b473db9a6adbda7b968a8.html` },
    ]
  },
  'roles': {
    file: 'roles.md',
    title: 'Business Roles and Authorizations',
    pages: [
      { title: 'Configuring Business Roles', url: `${BASE}/bee98746a42042109d1260f24dc2f890.html` },
      { title: 'Configuration Activities', url: `${BASE}/c4edd426410a4aa29ee9aa6448b4aeb5.html` },
    ]
  },
  'costing': {
    file: 'costing.md',
    title: 'Maintenance Order Costing',
    pages: [
      { title: 'Costs in Maintenance Orders', url: `${BASE}/c2a6395540104fa29db5295cfbd1e17c.html` },
      { title: 'Settlement of Maintenance Order Costs', url: `${BASE}/c1b8e6f2a3444d86a3426b63e05e04db.html` },
      { title: 'Analyzing Maintenance Order Costs', url: `${BASE}/2ba9ba8c384a42bb9c243f5bd58b330a.html` },
    ]
  },
};

const BATCH_SIZE = 4;

async function fetchPage(browser, url) {
  return withPage(browser, async (page) => {
    await page.goto(url, NAV_OPTS);
    const content = await page.evaluate(() => {
      document.querySelectorAll('script, style, noscript').forEach(el => el.remove());
      return document.body?.innerText?.trim() || '';
    });
    return filterNoise(content);
  }).catch(err => `ERROR fetching page: ${err.message}`);
}

(async () => {
  const topicArg = process.argv[3]; // node build-knowledge.js --topic <name>
  const topicsToFetch = topicArg && topicArg !== 'all' && TOPICS[topicArg]
    ? { [topicArg]: TOPICS[topicArg] }
    : TOPICS;

  fs.mkdirSync(OUT_DIR, { recursive: true });

  const browser = await launchBrowser();

  for (const [, topic] of Object.entries(topicsToFetch)) {
    const outFile = path.join(OUT_DIR, topic.file);
    process.stderr.write(`\nBuilding: ${topic.title} → ${topic.file}\n`);

    let md = `# ${topic.title}\n\n`;
    md += `> Source: Documentation Portal\n`;
    md += `> Cached: ${new Date().toISOString().split('T')[0]}\n\n---\n\n`;

    // Fetch pages in parallel batches
    for (let i = 0; i < topic.pages.length; i += BATCH_SIZE) {
      const batch = topic.pages.slice(i, i + BATCH_SIZE);
      process.stderr.write(`  Fetching batch [${i + 1}-${i + batch.length}]: ${batch.map(p => p.title).join(', ')}\n`);
      const contents = await Promise.all(batch.map(p => fetchPage(browser, p.url + '?locale=en-US')));
      batch.forEach((p, idx) => {
        md += `## ${p.title}\n\n[Source](${p.url}?locale=en-US)\n\n${contents[idx]}\n\n---\n\n`;
      });
    }

    fs.writeFileSync(outFile, md, 'utf8');
    process.stderr.write(`  Saved: ${outFile}\n`);
  }

  await browser.close();
  console.log('\nDone. Knowledge files written to:', OUT_DIR);
})();
