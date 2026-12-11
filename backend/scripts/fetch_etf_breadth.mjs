// ETF 分时累计成交额抓取（Node 版）。
// 东财 push2his 对 Python 的 TLS 指纹限流严重，Node fetch 可稳定批量抓。
// 输出 JSON 到 stdout 或 --out 指定文件，由 Python 脚本落库。

const UA = 'Mozilla/5.0 Chrome/138';
const UT = 'bd1d9ddb04089700cf9c27f6f7426281';
const CLIST = 'https://push2.eastmoney.com/api/qt/clist/get';
// push2his 域名会被服务端拒连（curl 52 / UND_ERR_SOCKET）；push2 同路径接口数据一致且稳定
const TRENDS = 'https://push2.eastmoney.com/api/qt/stock/trends2/get';
const HEADERS = { 'User-Agent': UA, 'Referer': 'https://quote.eastmoney.com/' };

// 11 类前缀（长在前，避免创业板吃掉创业板50）
const CATEGORIES = [
  ['创业板50', ['创业板50']],
  ['创业板', ['创业板']],
  ['中证1000', ['中证1000']],
  ['中证2000', ['中证2000']],
  ['中证500', ['中证500']],
  ['沪深300', ['沪深300']],
  ['上证50', ['上证50']],
  ['上证指数', ['上证指数', '上证综指']],
  ['科创50', ['科创50']],
  ['科创半导体', ['科创半导体']],
  ['中证A500', ['A500']],
];

function classify(name) {
  for (const [cat, prefixes] of CATEGORIES) {
    if (prefixes.some((p) => name.startsWith(p))) return cat;
  }
  return null;
}

async function getJson(url, params, retries = 4) {
  const target = new URL(url);
  for (const [k, v] of Object.entries(params)) target.searchParams.set(k, String(v));
  for (let i = 0; i < retries; i++) {
    try {
      const res = await fetch(target, { headers: HEADERS, signal: AbortSignal.timeout(15000) });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      return await res.json();
    } catch (e) {
      if (i === retries - 1) throw e;
      await new Promise((r) => setTimeout(r, 200 * (i + 1)));
    }
  }
}

async function main() {
  // 1. ETF 全集（17 页）
  const base = {
    pn: 1, pz: 100, po: 1, np: 1, ut: UT, fltt: 2, invt: 2, fid: 'f6',
    fs: 'b:MK0021,b:MK0022,b:MK0023,b:MK0024',
    fields: 'f12,f13,f14,f6',
  };
  const pages = await Promise.all(
    Array.from({ length: 17 }, (_, i) => getJson(CLIST, { ...base, pn: i + 1 }).catch(() => null)),
  );
  let all = pages.flatMap((p) => p?.data?.diff || []);

  // 降级：东财清单被限流时用新浪 ETF 列表（node fetch 可达）
  if (!all.length) {
    console.error('东财清单被限流，降级到新浪 ETF 列表...');
    const SINA = 'https://vip.stock.finance.sina.com.cn/quotes_service/api/json_v2.php/Market_Center.getHQNodeData';
    const sinaPages = [];
    for (let pn = 1; pn <= 20; pn++) {
      try {
        const batch = await getJson(SINA, { page: pn, num: 100, sort: 'symbol', node: 'etf_hq_fund' }, 2);
        if (!Array.isArray(batch) || !batch.length) break;
        sinaPages.push(batch);
      } catch { break; }
    }
    all = sinaPages.flat().map((d) => ({
      f12: d.code,
      f13: String(d.code).startsWith('5') || String(d.code).startsWith('6') ? 1 : 0,
      f14: d.name,
      f6: d.amount,
    }));
    console.error(`新浪清单 ${all.length} 只`);
  }
  const universe = all
    .filter((d) => classify(String(d.f14 || '')))
    .map((d) => ({
      code: d.f12,
      market: Number(d.f13),
      name: d.f14,
      category: classify(d.f14),
    }));
  console.error(`候选 ${universe.length} 只`);

  // 2. 逐只分时（4 并发 + 120ms 间隔，与对方方案一致）
  const byCat = {};
  let times = [];
  let ok = 0;
  const sem = new Array(4).fill(null);
  let idx = 0;

  async function worker() {
    while (idx < universe.length) {
      const item = universe[idx++];
      try {
        const data = await getJson(TRENDS, {
          secid: `${item.market}.${item.code}`,
          fields1: 'f1,f2,f3,f4,f5,f6,f7,f8',
          fields2: 'f51,f52,f53,f54,f55,f56,f57,f58',
          iscr: 0, ndays: 1, ut: UT,
        });
        const trends = data?.data?.trends || [];
        for (const line of trends) {
          const parts = String(line).split(',');
          if (parts.length < 7) continue;
          const hhmm = parts[0].slice(-5);
          const amount = Number(parts[6]);
          if (!Number.isFinite(amount)) continue;
          if (!times.includes(hhmm)) times.push(hhmm);
          (byCat[item.category] ||= {})[hhmm] = ((byCat[item.category] || {})[hhmm] || 0) + amount;
        }
        ok++;
      } catch (e) {
        // 单只失败静默跳过
      }
      await new Promise((r) => setTimeout(r, 120));
    }
  }
  await Promise.all(sem.map(() => worker()));
  times.sort();
  console.error(`拿到分时 ${ok}/${universe.length} 只，时间轴 ${times.length} 点`);

  // 3. 生成 payload
  const series = {};
  for (const [cat] of CATEGORIES) {
    let cum = 0;
    series[cat] = times.map((t) => {
      cum += byCat[cat]?.[t] || 0;
      return Number((cum / 1e8).toFixed(4));
    });
  }
  const payload = {
    times,
    series,
    etf_count: universe.length,
    category_counts: universe.reduce((m, i) => ((m[i.category] = (m[i.category] || 0) + 1), m), {}),
  };
  process.stdout.write(JSON.stringify(payload));
}

main().catch((e) => {
  console.error('FAIL', e.message);
  process.exit(1);
});
