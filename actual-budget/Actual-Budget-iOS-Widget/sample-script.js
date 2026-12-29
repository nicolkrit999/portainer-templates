// === 📦 CONFIGURATION VARIABLES ===

// 🔑 Your Actual Budget sync ID (Settings → Advanced → Sync ID) (change)
const syncId = "example-sync-id";

// 🔐 API key set in your actual-http-api server (must match the `API_KEY` env variable) (change)
const apiKey = "example-api-key";

// 🌐 Base URL of your actual-http-api instance (no trailing slash) (change)
// In this repo's setup the API has no public hostname: the phone must be on the LAN or the tailnet.
const apiBaseUrl = "https://actual-http-api.example.com";

// 🔒 Budget end-to-end encryption password, NOT the server login password.
// Leave it as "" if your budget is not encrypted. (change)
const encryptionPassword = ""; // e.g. "example-encryption-password"

// 📁 What to display, in this order (change)
// Each entry can be a category name (shown under its group's header)
// or a category group name (shows every category in it with a non-zero balance).
const targetNames = [
  "example-group-1",
  "example-group-2",
];

// 💸 Currency formatting (change if needed)
const currencyPrefix = "$"; // Symbol shown before the number
const currencySuffix = ""; // Text shown after the number

// === 🎨 APPEARANCE SETTINGS (Catppuccin Mocha) ===

const mocha = {
  base: "#1e1e2e",
  crust: "#11111b",
  surface0: "#313244",
  overlay1: "#7f849c",
  subtext0: "#a6adc8",
  text: "#cdd6f4",
  mauve: "#cba6f7",
  red: "#f38ba8",
  peach: "#fab387",
  green: "#a6e3a1",
};

const textColor = new Color(mocha.text); // Category name
const groupTitleColor = new Color(mocha.mauve); // Group header
const footerTextColor = new Color(mocha.overlay1); // Footer line
const positiveColor = new Color(mocha.green); // Balance > 0
const zeroColor = new Color(mocha.subtext0); // Balance = 0
const negativeColor = new Color(mocha.red); // Balance < 0

// Layout
const footerTextSize = 10;
const widgetPadding = 14; // Padding around widget edges
const columnSpacing = 14; // Space between columns

// Text styles, biggest first. The first one that fits the whole list is used.
const presets = [
  { text: 16, title: 13, gap: 8, columns: 1 },
  { text: 14, title: 12, gap: 5, columns: 1 },
  { text: 13, title: 11, gap: 3, columns: 1 },
  { text: 12, title: 11, gap: 3, columns: 2 },
  { text: 11, title: 10, gap: 2, columns: 2 },
];

// === 🔍 UNCATEGORISED TRANSACTIONS SETTINGS ===

const lookbackDays = 30; // Days to look back for uncategorised txns
const uncategorisedBgColor = new Color(mocha.surface0); // Background box color
const uncategorisedTextColor = new Color(mocha.peach); // Text color
const uncategorisedBoxPadding = 6; // Padding inside the summary box
const uncategorisedFontSize = 12; // Font size for uncategorised summary

// === ⚙️ BEHAVIOUR SETTINGS ===

const enableDebugLogging = true; // Log fetch/debug info to console

// === 🔧 Helper: Format Amount
function formatAmount(amount) {
  const abs = Math.abs(amount);
  const formatted = `${currencyPrefix}${(abs / 100).toFixed(2)}${currencySuffix}`;
  return amount < 0 ? `-${formatted}` : formatted;
}

// === 📆 Helper: ISO date N days ago
function isoDateNDaysAgo(n) {
  const d = new Date();
  d.setDate(d.getDate() - n);
  return d.toISOString().slice(0, 10);
}

// === 📅 Format timestamps
const now = new Date();
const isoMonth = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}`;

const timeFormatter = new DateFormatter();
timeFormatter.useNoDateStyle();
timeFormatter.useShortTimeStyle();

// === 🧾 Try loading cache
let w = new ListWidget();
w.backgroundColor = new Color(mocha.base);

const apiHeaders = {
  "x-api-key": apiKey,
  accept: "application/json",
};
if (encryptionPassword) {
  apiHeaders["budget-encryption-password"] = encryptionPassword;
}
let cache = null;
let data,
  lastSuccessTime,
  failedNow = false;

if (Keychain.contains("actual-cache")) {
  try {
    cache = JSON.parse(Keychain.get("actual-cache"));
  } catch (e) {
    console.warn("⚠️ Cache could not be parsed");
  }
}

const req = new Request(
  `${apiBaseUrl}/v1/budgets/${syncId}/months/${isoMonth}/categorygroups`,
);
req.headers = apiHeaders;

try {
  data = await req.loadJSON();
  if (!Array.isArray(data.data)) throw new Error(data.error || "Invalid API response");
  Keychain.set(
    "actual-cache",
    JSON.stringify({ timestamp: now.toISOString(), data }),
  );
  lastSuccessTime = now;
} catch (e) {
  console.error("❌ API fetch failed:", e);
  if (Array.isArray(cache?.data?.data)) {
    data = cache.data;
    lastSuccessTime = new Date(cache.timestamp || Date.now());
    failedNow = true;
  } else {
    w.addText("❌ No data & no cache available.").textColor = negativeColor;
    Script.setWidget(w);
    Script.complete();
    return;
  }
}

// === 🧾 Fetch uncategorised transactions
const accountsReq = new Request(`${apiBaseUrl}/v1/budgets/${syncId}/accounts`);
accountsReq.headers = apiHeaders;

let uncategorised = [];
let accountStats = [];

let accountData;
try {
  accountData = await accountsReq.loadJSON();
  const validAccounts = accountData.data.filter(
    (a) => !a.closed && !a.offbudget,
  );
  if (enableDebugLogging)
    console.log(`✅ Found ${validAccounts.length} accounts`);

  const sinceDate = isoDateNDaysAgo(lookbackDays);

  for (let acc of validAccounts) {
    const txUrl = `${apiBaseUrl}/v1/budgets/${syncId}/accounts/${acc.id}/transactions?since_date=${sinceDate}`;
    const txReq = new Request(txUrl);
    txReq.headers = apiHeaders;

    try {
      const txData = await txReq.loadJSON();
      const uncats = txData.data.filter(
        (tx) => !tx.category && !tx.transfer_id && !tx.starting_balance_flag,
      );

      uncategorised.push(...uncats);

      if (enableDebugLogging) {
        console.log(
          `📒 ${acc.name}: ${uncats.length} uncategorised / ${txData.data.length} total`,
        );
        for (const tx of uncats) {
          console.log(`  - ${formatAmount(tx.amount)} on ${tx.date}`);
        }
      }

      accountStats.push({
        name: acc.name,
        total: txData.data.length,
        uncategorised: uncats.length,
        error: false,
      });
    } catch (err) {
      console.warn(
        `❌ Failed to fetch transactions for '${acc.name}' (${acc.id})`,
      );
      console.warn(err.message || err);
      accountStats.push({
        name: acc.name,
        total: 0,
        uncategorised: 0,
        error: true,
      });
      failedNow = true;
    }
  }
} catch (err) {
  console.error("❌ Failed to fetch account list");
  console.error(err.message || err);
  failedNow = true;
}

if (enableDebugLogging) {
  console.log(
    `📦 Uncategorised transactions pulled from ${failedNow ? "cache" : "API"} | Count: ${uncategorised.length}`,
  );
}

// === 📂 Build the list of category groups
const groups = data.data.reduce((list, g) => list.concat(g), []);
const sections = [];

function sectionFor(title) {
  let section = sections.find((x) => x.title === title);
  if (!section) {
    section = { title, cats: [] };
    sections.push(section);
  }
  return section;
}

function addCategory(section, cat) {
  if (!section.cats.some((c) => c.id === cat.id && c.name === cat.name)) {
    section.cats.push(cat);
  }
}

for (const wanted of targetNames) {
  const group = groups.find((g) => g.name.trim() === wanted.trim());
  if (group) {
    const cats = group.categories.filter((c) => !c.hidden && c.balance !== 0);
    if (cats.length) {
      const section = sectionFor(group.name);
      cats.forEach((c) => addCategory(section, c));
    }
    continue;
  }

  let found = false;
  for (const g of groups) {
    for (const cat of g.categories) {
      if (cat.name.trim() !== wanted.trim()) continue;
      // Categories named explicitly are shown even with a zero balance
      addCategory(sectionFor(g.name), cat);
      found = true;
    }
  }
  if (!found) sectionFor(`❌ '${wanted}' not found`);
}

// === 📐 Fit the list into the widget size
// iOS widgets cannot scroll: shrink text, add columns, then split into pages.
const family = config.widgetFamily || "large";
const isShort = family === "small" || family === "medium";
const widgetHeight = isShort ? 158 : 354;
const maxColumns = { small: 1, medium: 2, large: 2, extraLarge: 3 }[family] || 2;

const footerHeight = failedNow ? 28 : 16;
const uncatHeight = uncategorised.length ? 34 : 0;
const listHeight = widgetHeight - widgetPadding * 2 - footerHeight - uncatHeight;

function layout(preset) {
  const rowHeight = preset.text * 1.2 + preset.gap;
  const titleHeight = preset.title * 1.2 + preset.gap;
  const columns = [[]];
  let used = 0;

  function add(item, height) {
    columns[columns.length - 1].push(item);
    used += height;
  }
  function newColumn() {
    columns.push([]);
    used = 0;
  }

  for (const section of sections) {
    let space = used ? preset.gap + 4 : 0;
    // Never leave a header alone at the bottom of a column
    const needed = space + titleHeight + (section.cats.length ? rowHeight : 0);
    if (used && used + needed > listHeight) {
      newColumn();
      space = 0;
    }
    if (space) add({ spacer: space }, space);
    add({ title: section.title }, titleHeight);

    for (const cat of section.cats) {
      if (used + rowHeight > listHeight) {
        newColumn();
        add({ title: section.title }, titleHeight);
      }
      add({ cat }, rowHeight);
    }
  }
  return columns;
}

// Medium widgets use two columns sooner than larger ones
const usable = presets.filter((p) => p.columns <= maxColumns);
let preset, columns;
for (preset of usable) {
  columns = layout(preset);
  if (columns.length <= preset.columns) break;
}

// Still too long: use every column and pick the page from the widget parameter
const perPage = columns.length > preset.columns ? maxColumns : preset.columns;
const pageCount = Math.max(1, Math.ceil(columns.length / perPage));
const page = Math.min(Math.max(parseInt(args.widgetParameter) || 1, 1), pageCount);
const visible = columns.slice((page - 1) * perPage, page * perPage);

// === 🖼 Draw the columns
const body = w.addStack();
body.layoutHorizontally();
body.topAlignContent();

visible.forEach((items, i) => {
  if (i > 0) body.addSpacer(columnSpacing);
  const column = body.addStack();
  column.layoutVertically();

  for (const item of items) {
    if (item.spacer) {
      column.addSpacer(item.spacer);
      continue;
    }

    const row = column.addStack();
    row.layoutHorizontally();
    row.centerAlignContent();

    if (item.title) {
      const title = row.addText(item.title);
      title.font = Font.boldSystemFont(preset.title);
      title.textColor = groupTitleColor;
      title.lineLimit = 1;
      row.addSpacer();
    } else {
      const name = row.addText(item.cat.name);
      name.font = Font.systemFont(preset.text);
      name.textColor = textColor;
      name.lineLimit = 1;
      name.minimumScaleFactor = 0.8;

      row.addSpacer();

      const balance = row.addText(formatAmount(item.cat.balance));
      balance.font = Font.boldSystemFont(preset.text);
      balance.lineLimit = 1;
      balance.textColor =
        item.cat.balance > 0
          ? positiveColor
          : item.cat.balance < 0
            ? negativeColor
            : zeroColor;
    }
    column.addSpacer(preset.gap);
  }
});

w.addSpacer();

// === 📦 Insert uncategorised transaction box (if applicable)
if (uncategorised.length >= 1) {
  const totalAmount = uncategorised.reduce((sum, tx) => sum + tx.amount, 0);

  const uncatBox = w.addStack();
  uncatBox.backgroundColor = uncategorisedBgColor;
  uncatBox.cornerRadius = 8;
  uncatBox.setPadding(
    uncategorisedBoxPadding,
    uncategorisedBoxPadding,
    uncategorisedBoxPadding,
    uncategorisedBoxPadding,
  );

  const uncatText = uncatBox.addText(
    `${uncategorised.length} uncategorised: ${formatAmount(totalAmount)} • past ${lookbackDays} days`,
  );
  uncatText.font = Font.mediumSystemFont(uncategorisedFontSize);
  uncatText.textColor = uncategorisedTextColor;
  uncatText.lineLimit = 1;
  uncatText.minimumScaleFactor = 0.7;
  uncatBox.addSpacer();

  w.addSpacer(6);
}

// === 🕓 Footer
function addFooter(line) {
  const text = w.addText(line);
  text.font = Font.systemFont(footerTextSize);
  text.textColor = footerTextColor;
}

const pageNote = pageCount > 1 ? ` • page ${page}/${pageCount}` : "";
if (failedNow) {
  addFooter(`❌ Failed: ${timeFormatter.string(now)}`);
  addFooter(`🕓 Last retrieved: ${timeFormatter.string(lastSuccessTime)}${pageNote}`);
} else {
  addFooter(`Last retrieved: ${timeFormatter.string(lastSuccessTime)}${pageNote}`);
}

// === 🔁 Auto-refresh
const refreshInterval = failedNow ? 30 : 360; // in minutes
w.refreshAfterDate = new Date(Date.now() + refreshInterval * 60 * 1000);

// === 📱 Display widget
w.setPadding(widgetPadding, widgetPadding, widgetPadding, widgetPadding);
Script.setWidget(w);
if (!config.runsInWidget) await w.presentLarge();
Script.complete();
