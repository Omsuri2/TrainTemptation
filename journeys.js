// Fares and trip search. No page code here, so it can be tested on its own.
const Journeys = (() => {
  // First AC base fares, Trains at a Glance fare table (peak column). Slabs: 10 km to 1000, 25 km to 2500, then 50 km.
  const mail = [2746,2765,2787,2808,2831,2851,2871,2894,2913,2935, 2981,3023,3066,3109,3154,3195,3240,3284,3327,3369,3414,3456,3500,3544,3588,3631,3674,3715,3761,3803,3848,3890,3936,3976,4022,4064,4108,4151,4196,4237,4282,4324,4368,4411,4456,4498,4542,4586,4628,4672,4701,4728,4757,4784,4813,4840,4870,4895,4924,4952,4982,5008,5039,5064,5095,5120,5149,5176,5206,5233, 5289,5345,5401,5457,5513,5568,5626,5683,5737,5793,5849,5907,5961,6019,6074,6131,6185,6243,6299,6355,6410,6466,6524,6579,6635,6691,6748,6803,6860,6916];
  const premium = [3141,3152,3184,3208,3229,3250,3272,3303,3325,3346, 3403,3445,3500,3552,3592,3641,3690,3753,3801,3844,3890,3949,3992,4034,4089,4145,4186,4239,4293,4329,4381,4434,4484,4534,4585,4635,4683,4730,4778,4826,4872,4918,4985,5030,5076,5118,5184,5228,5270,5335,5353,5394,5410,5448,5488,5525,5538,5574,5610,5645,5681,5714,5748,5754,5814,5818,5848,5880,5939,5967, 6025,6080,6133,6215,6264,6343,6388,6463,6539,6578,6650,6720,6790,6859];
  const slab = km => km <= 1000 ? { i: Math.max(0, Math.ceil((km - 900) / 10) - 1), top: Math.max(910, Math.ceil(km / 10) * 10) }
    : km <= 2500 ? { i: 10 + Math.ceil((km - 1000) / 25) - 1, top: Math.ceil(km / 25) * 25 } : { i: 70 + Math.ceil((km - 2500) / 50) - 1, top: Math.ceil(km / 50) * 50 };
  // Two revisions since that table (July and December 2025) added 2 paise per km each.
  function fare(km, type, superfast) {
    const { i, top } = slab(km), prem = type !== 'Express', table = prem ? premium : mail;
    const base = Math.round(table[Math.min(i, table.length - 1)] + top * .04);
    const extras = prem ? 0 : 60 + (superfast ? 75 : 0); // reservation + superfast
    const each = Math.ceil((base + extras) * 1.05 / 5 - 1e-9) * 5; // 5% GST, rounded up to the next 5 rupees
    return { base, extras, gst: each - base - extras, each }; // for one person
  }
  const km = (a, b) => { const r = Math.PI / 180, x = Math.sin((b[3] - a[3]) * r / 2) ** 2 + Math.cos(a[3] * r) * Math.cos(b[3] * r) * Math.sin((b[4] - a[4]) * r / 2) ** 2; return 12742 * Math.asin(Math.sqrt(x)); };
  // Every 24h+ trip from the given stations, one per train and place, cheapest first.
  function search(trains, places, codes) {
    const from = new Set(codes), out = [];
    for (const t of trains) {
      const seen = new Map();
      t.s.forEach((a, i) => {
        if (!from.has(a[0])) return;
        for (const p of places) {
          let best = null;
          for (const [code, road] of p.h) {
            for (let j = i + 1; j < t.s.length; j++) { const z = t.s[j]; if (z[0] === code && z[1] - a[2] >= 1440 && (!best || road < best.road)) best = { j, road }; }
          }
          if (!best) continue;
          const z = t.s[best.j], shift = Math.floor(a[2] / 1440), days = [...t.d].map((_, d) => t.d[(d - shift % 7 + 7) % 7]).join('');
          const trip = { t, p, i, j: best.j, road: best.road, from: a[0], to: z[0], dep: a[2], arr: z[1], min: z[1] - a[2], km: z[3] - a[3], days, f: fare(z[4] - a[4], t.t, t.sf) };
          const old = seen.get(p.id); if (!old || trip.f.each < old.f.each) seen.set(p.id, trip);
        }
      });
      out.push(...seen.values());
    }
    return out.sort((x, y) => x.f.each - y.f.each || x.min - y.min);
  }
  // Trains home: from any station near the place to any of the home stations, cheapest first.
  function back(trains, p, homes) {
    const home = new Set(homes), best = new Map();
    for (const t of trains) for (const [code, road] of p.h) {
      const i = t.s.findIndex(s => s[0] === code); if (i < 0) continue;
      const j = t.s.findIndex((s, k) => k > i && home.has(s[0])); if (j < 0) continue;
      const a = t.s[i], z = t.s[j], shift = Math.floor(a[2] / 1440), days = [...t.d].map((_, d) => t.d[(d - shift % 7 + 7) % 7]).join('');
      const r = { t, p, i, j, road, from: code, to: z[0], dep: a[2], arr: z[1], min: z[1] - a[2], km: z[3] - a[3], days, f: fare(z[4] - a[4], t.t, t.sf) }, old = best.get(t.n);
      if (!old || road < old.road) best.set(t.n, r);
    }
    return [...best.values()].sort((x, y) => x.f.each - y.f.each || x.min - y.min);
  }
  // Sights from the window: a sight counts when it lies almost on the line between two consecutive stops.
  // The optional pattern keeps out stops that are on the same side of a bridge.
  const SIGHTS = [
    ['Chambal ravines', 'A maze of eroded clay hills, then a high bridge over the Chambal', 26.66, 77.905],
    ['Yamuna at Agra', 'The river, close to the old fort and the Taj', 27.187, 78.03, /TDL/],
    ['Narmada at Narmadapuram', 'A long bridge over the wide Narmada, with forested hills just north of it', 22.765, 77.715],
    ['Satpura hills', 'Curves, tunnels and forest between Itarsi and Betul', 22.35, 77.85],
    ['Tapti near Bhusaval', 'A river crossing with banana farms on both sides', 21.07, 75.8, /BSL-(KNW|ET|RKMP)|(BAU|BPL)-BSL/],
    ['Tapti at Surat', 'The river just north of Surat', 21.215, 72.83, /(BRC|AKV|BH|KSB)-ST/],
    ['Narmada at Bharuch', 'The river near its mouth, beside the old Golden Bridge', 21.688, 73.004, /(BRC|BH)-ST|AKV-(BRC|BH)/],
    ['Mahi river', 'A deep, sandy valley between Anand and Vadodara', 22.45, 73.07],
    ['Kasara Ghat', 'Tunnels and viaducts through the Western Ghats, with waterfalls in the rains', 19.66, 73.5],
    ['Bhor Ghat', 'Dozens of tunnels and valley views on the climb to Lonavala', 18.77, 73.36, /KYN-(PUNE|LNL)|KJT-|PNVL-PUNE/],
    ['Karbude tunnel', 'More than six kilometres of darkness on the Konkan coast', 17.09, 73.42, /(PNVL|CHI)-RN/],
    ['Panval Nadi viaduct', 'One of India\'s tallest rail viaducts, just south of Ratnagiri', 17, 73.37, /MAO-RN|RN-(THVM|SWV)|KRMI-RN/],
    ['Zuari bridge, Goa', 'Wide water, palms and fishing boats', 15.41, 73.91],
    ['Sharavati at Honnavar', 'A broad estuary dotted with green islands', 14.27, 74.46],
    ['Netravati at Mangaluru', 'Coconut islands and a long river bridge', 12.84, 74.87, /-MAJN/],
    ['Palakkad Gap', 'Tall hills on both sides at the one low pass into Kerala', 10.85, 76.79],
    ['Bharathapuzha', 'The line follows Kerala\'s longest-loved river past sandbanks and palms', 10.8, 76.03],
    ['Ashtamudi Lake', 'Backwaters and Chinese fishing nets near Kollam', 8.94, 76.56],
    ['Southern tip of the Ghats', 'Rocky peaks, lotus ponds and wind farms near Nagercoil', 8.25, 77.35],
    ['Krishna near Raichur', 'A wide, boulder-strewn river on the Deccan', 16.37, 77.33],
    ['Krishna at Vijayawada', 'A long bridge below the Prakasam Barrage', 16.503, 80.612, /BZA-(RU|OGL|MAS|CLX|GDR|TEL|MS|GNT|NLR|PER|NYP)$/],
    ['Godavari near Ramagundam', 'The upper Godavari, very wide after the rains', 18.8, 79.45],
    ['Godavari at Rajahmundry', 'One of Asia\'s longest road and rail bridges, nearly three kilometres of water', 17, 81.765, /BZA-(VZM|RJY|SLO|VSKP|TUNI|ANV|DVD)|EE-RJY|RJY-(TDD|RYP|TNKU)|NDD-RJY|GVN-NDD/],
    ['Chilika Lake', 'The track runs beside the lagoon. Look for birds and fishing boats', 19.6, 85.12],
    ['Mahanadi at Cuttack', 'A very long bridge over Odisha\'s great river', 20.49, 85.9],
    ['Ganga at Farakka', 'The train crosses on top of the Farakka Barrage', 24.805, 87.93],
    ['Teesta', 'The river that comes down from Sikkim, with hills behind on a clear day', 26.53, 88.76, /^(?!JPE-NJP)/],
    ['Saraighat Bridge', 'The Brahmaputra at Guwahati', 26.175, 91.672, /KYQ-RNY|GHY-RNY/],
    ['Bogibeel Bridge', 'India\'s longest rail and road bridge, nearly five kilometres over the Brahmaputra', 27.4, 94.76],
    ['Barail hills', 'Tunnels and tall viaducts through green hills', 25.35, 93.05],
    ['Kosi at Kursela', 'A restless, braided river near the Ganga', 25.44, 87.25, /KIR|KTRH/],
    ['Ganga at Mokama', 'The long crossing at Rajendra Bridge', 25.375, 85.99, /BJU-(HTZ|HTZU|MKA|PNBE)|HTZU-RJO/],
    ['Ganga at Varanasi', 'The curve of the ghats, seen from Malviya Bridge', 25.322, 83.035, /BSB-DDU|DDU-KEI/],
    ['Son at Dehri', 'About three kilometres of bridge over sandbanks', 24.92, 84.13, /DDU-(GAYA|KQR)|GAYA-SSM|DOS-GAYA/],
    ['Son at Koilwar', 'A lattice bridge from the 1860s', 25.565, 84.795],
    ['Yamuna at Prayagraj', 'The old Naini Bridge, just above the meeting of the rivers', 25.425, 81.862, /(DDU|MZP|NYN)-PRYJ|PRYJ-(STA|MKP)|CNB-DDU/],
    ['Ganga at Kanpur', 'The river on the way to Lucknow', 26.468, 80.375, /CNB-(LKO|LJN|ON)$/],
    ['Parasnath Hill', 'Jharkhand\'s highest peak, standing alone above the forest', 23.98, 86.05],
    ['Rajaji forest', 'Sal forest and dry riverbeds. Trains slow down for elephants', 30.05, 78.15],
    ['Aravallis at Abu Road', 'Rocky ridges below Mount Abu', 24.6, 72.85],
    ['Thar Desert', 'Scrub, sand and lone khejri trees all the way to Jaisalmer', 26.95, 71.4],
    ['Sutlej', 'The river between Ludhiana and Phillaur', 31.01, 75.79, /LDH/],
    ['Beas', 'A quiet river crossing in the Punjab farmland', 31.52, 75.29, /^(?!BEAS-JNL|ASR-BEAS)/],
    ['Tawi gorge and tunnels', 'The Himalayan foothills begin north of Jammu', 32.8, 74.95],
  ];
  function sights(x, st) {
    const out = [];
    for (let i = x.i + 1; i <= x.j; i++) {
      const a = x.t.s[i - 1], z = x.t.s[i], A = st.get(a[0]), Z = st.get(z[0]); if (!A || !Z) continue;
      const gap = km(A, Z), key = [a[0], z[0]].sort().join('-');
      for (const [n, about, lat, lon, only] of SIGHTS) {
        const q = [0, 0, 0, lat, lon], d1 = km(A, q), d2 = km(q, Z);
        if (d1 + d2 - gap > Math.max(4, gap * .06) || only && !only.test(key) || out.some(o => o.n === n)) continue;
        const at = Math.round((a[2] + (z[1] - a[2]) * d1 / (d1 + d2 || 1)) / 5) * 5, h = at % 1440;
        out.push({ n, about, at, light: h >= 375 && h < 1110, after: a[0], before: z[0] });
      }
    }
    return out.sort((p, q) => p.at - q.at);
  }
  const crossings = (dep, arr, at) => Math.floor((arr - at) / 1440) - Math.floor((dep - at) / 1440);
  return { fare, search, back, sights, SIGHTS, km, sunrises: x => crossings(x.dep, x.arr, 375), sunsets: x => crossings(x.dep, x.arr, 1080) };
})();
if (typeof module !== 'undefined') module.exports = Journeys;
