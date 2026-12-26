const fs = require("node:fs/promises");
const path = require("node:path");
const { chromium } = require("playwright");

async function main() {
  const output = path.join("results", "screenshots");
  await fs.mkdir(output, { recursive: true });
  const browser = await chromium.launch({ channel: "msedge", headless: true });
  try {
    const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
    const targets = process.argv[2] === "jobs"
      ? [
          ["resourcemanager.png", "http://127.0.0.1:8088/cluster", "Active Nodes"],
          ["jobs.png", "http://127.0.0.1:8088/cluster/apps/FINISHED", "NYC TLC category count"],
        ]
      : [
          ["namenode.png", "http://127.0.0.1:9870/dfshealth.html#tab-overview", "Live Nodes"],
          ["datanodes.png", "http://127.0.0.1:9870/dfshealth.html#tab-datanode", "Datanodes"],
          ["resourcemanager.png", "http://127.0.0.1:8088/cluster", "Active Nodes"],
        ];
    for (const [file, url, expected] of targets) {
      // Wait until Hadoop fills its dynamic tables before recording the UI.
      const response = await page.goto(url, { waitUntil: "networkidle" });
      // Changing a dashboard tab only changes the fragment, with no HTTP response.
      if (response && !response.ok()) throw new Error(`Dashboard request failed: ${url}`);
      await page.getByText(expected, { exact: false }).first().waitFor({ timeout: 15000 });
      await page.waitForLoadState("networkidle");
      await page.screenshot({ path: path.join(output, file), fullPage: true });
    }
  } finally {
    await browser.close();
  }
}

main().catch(error => {
  console.error(error.message);
  process.exitCode = 1;
});
