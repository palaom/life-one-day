# -*- coding: utf-8 -*-
"""把 jobs-db.json 内嵌进 index.html，数据驱动：随机分配岗位→人物，9 时段事件池 + 决策类型池抽 4。"""
import json, re, os

ROOT = os.path.dirname(__file__)
DB = os.path.join(ROOT, "jobs-db.json")
HTML = os.path.join(ROOT, "..", "index.html")

with open(DB, encoding="utf-8") as f:
    db = json.load(f)
jobs_json = json.dumps(db["jobs"], ensure_ascii=False)

JS = r"""
<script>
  /* ========== 内嵌岗位数据库（数据驱动） ========== */
  var DB_JOBS = __JOBS__;

  var SPEED_MS = [4200, 2600, 1500, 800];
  // 班次时间轴：early 凌晨早班 / day 常规白班 / late 晚型加班 / night 夜班跨午夜
  // 节点 period 决定取哪组事件模板；time 为该班次钟点，夜班允许跨 0 点
  var SHIFT_DEFS = {
    early: [
      {time:"03:30", period:"wake"},
      {time:"04:00", period:"morning_peak"},
      {time:"04:40", period:"morning_peak"},
      {time:"05:30", period:"forenoon"},
      {time:"06:30", period:"forenoon"},
      {time:"07:30", period:"noon"},
      {time:"08:30", period:"noon", dslot:"noon"},
      {time:"09:20", period:"noon", sleep:"lunch"},
      {time:"10:30", period:"afternoon_low"},
      {time:"11:30", period:"afternoon_low", dslot:"afternoon_low"},
      {time:"12:30", period:"evening_peak"},
      {time:"13:20", period:"evening_peak", dslot:"evening_peak"},
      {time:"14:00", period:"evening"}
    ],
    day: [
      {time:"07:30", period:"wake"},
      {time:"08:00", period:"morning_peak"},
      {time:"08:40", period:"morning_peak"},
      {time:"09:20", period:"forenoon"},
      {time:"10:10", period:"forenoon"},
      {time:"11:10", period:"noon"},
      {time:"12:00", period:"noon", dslot:"noon"},
      {time:"12:40", period:"noon", sleep:"lunch"},
      {time:"14:30", period:"afternoon_low"},
      {time:"15:30", period:"afternoon_low", dslot:"afternoon_low"},
      {time:"16:30", period:"evening_peak"},
      {time:"17:30", period:"evening_peak"},
      {time:"18:30", period:"evening_peak", dslot:"evening_peak"},
      {time:"19:30", period:"evening"},
      {time:"20:30", period:"evening"},
      {time:"21:30", period:"night", dslot:"night"},
      {time:"22:30", period:"night"},
      {time:"23:20", period:"bedtime", sleep:"night"}
    ],
    late: [
      {time:"10:00", period:"wake"},
      {time:"10:30", period:"morning_peak"},
      {time:"11:10", period:"forenoon"},
      {time:"12:00", period:"noon", dslot:"noon"},
      {time:"12:40", period:"noon", sleep:"lunch"},
      {time:"14:30", period:"afternoon_low"},
      {time:"15:30", period:"afternoon_low", dslot:"afternoon_low"},
      {time:"16:30", period:"evening_peak"},
      {time:"17:30", period:"evening_peak"},
      {time:"18:30", period:"evening_peak", dslot:"evening_peak"},
      {time:"19:30", period:"evening"},
      {time:"20:30", period:"evening"},
      {time:"21:30", period:"night", dslot:"night"},
      {time:"22:30", period:"night"},
      {time:"23:40", period:"late_night"}
    ],
    night: [
      // 凌晨段：前夜夜班收尾、交班、下班回家
      {time:"00:20", period:"late_night"},
      {time:"02:00", period:"late_night"},
      {time:"04:30", period:"late_dawn"},
      {time:"06:30", period:"late_dawn"},
      {time:"07:30", period:"morning_peak", dslot:"noon"},
      {time:"08:00", period:"bedtime", sleep:"night"},
      // 夜间段：新夜班接班值守，未下班收尾（二次上岗）
      {time:"20:00", period:"evening_peak", dslot:"evening_peak", reopen:true},
      {time:"21:00", period:"evening"},
      {time:"22:00", period:"night", dslot:"night"},
      {time:"23:30", period:"night"}
    ]
  };
  var DECISION_SLOTS = ["noon", "afternoon_low", "evening_peak", "night"];
  var SLOT_TIME = { noon:"12:00", afternoon_low:"15:30", evening_peak:"18:30", night:"21:30" };
  var LIFE_TYPES = ["leisure", "rest", "family"];
  var SLOT_OF = {};

  var JOB = null, persona = null, SCHED = "day", TOTAL_ON = 0;
  var PERSONAL = null; // 按人物属性算的基线修正：incomeFactor / healthAdj / moodAdj
  // 编制/事业岗：加班默认记调休、不发现金加班费；仅选项显式 otPay:true 才按加班计发
  var PUBLIC_BODY = ["civil_servant", "school_teacher", "night_nurse", "university_teacher", "attending_doctor"];
  var LIB = {}, DECISIONS = [], ASSIGNED = {};
  var selected = {}, moodDelta = 0, healthDelta = 0, pools = {}, modPool = [];
  var incomeDelta = 0, unitsDelta = 0, hoursDelta = 0;
  var OFF_POOL = [];
  var poolUsed = {};
  var offUsed = [];
  var eventUsed = [];
  var ctx = { leave:false, overtime:false, rested:false };
  var currentMode = 'normal';
  var queue = [], totalNodes = 0, timer = null, playing = false, speedIdx = 1, pendingDecision = null;

  function clamp(n){ return Math.max(5, Math.min(99, n)); }
  function rnd(n){ return Math.floor(Math.random() * n); }

  // 按岗位薪酬模型折算收入：纯计件 / 底薪+计件 / 抽成扣成本 / 日底薪+提成加班
  // baseUnits 全天基准单量，units 实际累计单量，progress 0~1 已推进进度（固定底薪按进度摊）
  function dayIncome(pay, baseUnits, units, progress, incomeAdj, hoursAdj){
    var base = 0, extra = 0, wd = pay.workDays || 21.75;
    units = Math.max(0, units); progress = progress == null ? 1 : progress;
    if(pay.model === 'piece'){
      base = pay.baseSalary ? (pay.baseSalary/wd)*progress : 0;
      extra = units*(pay.perUnit||0);
    } else if(pay.model === 'commission'){
      var gross = pay.gross*(units/(baseUnits||units||1));
      extra = gross*(1-(pay.commissionRate||0)) - ((pay.rental||0)+(pay.energy||0))*progress;
    } else {
      var bonusDay = (pay.annualBonus||0)/261; // 年终绩效/津贴按全年 261 个工作日折算到日基准（不计入加班时薪基数）
      base = ((pay.baseMonthly||0)/wd + bonusDay)*progress;
      // 工作日加班按 1.5 倍时薪折算：时薪 = 月薪/计薪天数/日标准工时，再乘加班时长
      var hourWage = (pay.baseMonthly||0)/wd/(pay.baseHours||8);
      if(hoursAdj>0){ extra += hourWage*1.5*hoursAdj; }
      if(pay.commission){ extra += (pay.commission/wd)*(units/(baseUnits||12)); }
    }
    var factor = PERSONAL ? PERSONAL.incomeFactor : 1;
    var rfactor = PERSONAL ? PERSONAL.regionFactor : 1;
    return Math.round((base + extra) * factor * rfactor + incomeAdj);
  }
  function shuffle(a){ for(var i=a.length-1;i>0;i--){ var j=rnd(i+1); var t=a[i]; a[i]=a[j]; a[j]=t; } return a; }

  function periodToSlot(p){
    if(["wake","morning_peak","forenoon","noon"].indexOf(p) >= 0) return "noon";
    if(p === "afternoon_low") return "afternoon_low";
    if(["evening_peak","evening"].indexOf(p) >= 0) return "evening_peak";
    return "night";
  }

  function loadJob(job){
    JOB = job;
    SCHED = (job.profile && (job.profile.shift || job.profile.schedule)) || "day";
    LIB = (job.events && job.events.slots) || {};
    POOL = (job.events && job.events.pool) || {};
    DECISIONS = job.decisions || [];
    modPool = (job.mod || []).slice();
    var _ev = job.events || {};
    OFF_POOL = ((_ev.off || (_ev.slots && _ev.slots.off) || [])).slice();
    selected = {};
    moodDelta = 0; healthDelta = 0; incomeDelta = 0; unitsDelta = 0; hoursDelta = 0;
    PERSONAL = null;
    poolUsed = {}; offUsed = []; eventUsed = [];
    ctx = { leave:false, overtime:false, rested:false };
  }

  function pickFrom(key){
    var arr = POOL[key] || [];
    if(!arr.length) return "";
    poolUsed[key] = poolUsed[key] || [];
    var avail = arr.filter(function(x){ return poolUsed[key].indexOf(x) < 0; });
    if(!avail.length) avail = arr;
    var v = avail[rnd(avail.length)]; poolUsed[key].push(v); return v;
  }
  function fillSlots(tpl){
    var s = tpl
      .replace(/\{action\}/g, function(){ return pickFrom('action'); })
      .replace(/\{place\}/g, function(){ return pickFrom('place'); })
      .replace(/\{env\}/g, function(){ return pickFrom('env'); })
      .replace(/\{body\}/g, function(){ return pickFrom('body'); })
      .replace(/\{pos\}/g, function(){ return pickFrom('pos'); })
      .replace(/\{neg\}/g, function(){ return pickFrom('neg'); })
      .replace(/\{detail\}/g, function(){ return pickFrom('detail'); });
    if(s && !/[。！？…]$/.test(s)){ s += '。'; }
    return s;
  }
  function fillUnit(s){ return (s || "").replace(/\{unit\}/g, JOB.pay.unitName || '件'); }

  function decisionAllowed(d){
    var density = (JOB.profile && JOB.profile.coopDensity) || "中";
    // 低密度独立作业岗不开放同岗协作/顶岗类决策
    if(d.type === "coop" && density === "低") return false;
    return true;
  }
  function pickDecisions(){
    var allowed = DECISIONS.filter(decisionAllowed);
    var rest = allowed.filter(function(d){ return d.type === "rest"; });
    var ot = allowed.filter(function(d){ return d.type === "overtime"; });
    var pool = shuffle(allowed.filter(function(d){ return d.type !== "rest" && d.type !== "overtime"; })).slice();
    var assigned = {}, remain = [];
    SLOT_OF = {};
    // 本班次实际存在的决策槽位（period 归并后），缺槽位的班次不硬塞决策
    var defs = SHIFT_DEFS[SCHED] || SHIFT_DEFS.day;
    var avail = [];
    defs.forEach(function(d){ var s = periodToSlot(d.period); if(DECISION_SLOTS.indexOf(s) >= 0 && avail.indexOf(s) < 0) avail.push(s); });
    // 休息类优先占偏午槽位：noon > afternoon_low > evening_peak > night
    if(rest.length){
      var r = rest[0], rOrder = ["noon", "afternoon_low", "evening_peak", "night"];
      for(var k = 0; k < rOrder.length; k++){ if(avail.indexOf(rOrder[k]) >= 0 && !assigned[rOrder[k]]){ assigned[rOrder[k]] = r; SLOT_OF[r.id] = rOrder[k]; break; } }
    }
    // 收尾/加班优先占偏晚槽位：evening_peak > night > afternoon_low > noon
    if(ot.length){
      var o = ot[0], oOrder = ["evening_peak", "night", "afternoon_low", "noon"];
      for(k = 0; k < oOrder.length; k++){ if(avail.indexOf(oOrder[k]) >= 0 && !assigned[oOrder[k]]){ assigned[oOrder[k]] = o; SLOT_OF[o.id] = oOrder[k]; break; } }
    }
    pool.forEach(function(d){
      var s = periodToSlot(d.period);
      if(avail.indexOf(s) >= 0 && !assigned[s]){ assigned[s] = d; SLOT_OF[d.id] = s; }
      else { remain.push(d); }
    });
    // 夜间位只放生活类（收工后居家/睡前安排），避免在岗冲突语境
    var life = remain.filter(function(d){ return LIFE_TYPES.indexOf(d.type) >= 0; });
    var work = remain.filter(function(d){ return LIFE_TYPES.indexOf(d.type) < 0; });
    if(avail.indexOf("night") >= 0 && !assigned["night"]){
      var n = life.shift() || work.shift();
      if(n){ assigned["night"] = n; SLOT_OF[n.id] = "night"; }
    }
    // 其余空槽补位：优先晚间语境 → 午后 → 午间，避免早间决策塞进夜间
    var prefer = ["evening_peak", "afternoon_low", "noon"];
    avail.forEach(function(s){
      if(assigned[s]) return;
      var picked = null;
      for(var k = 0; k < prefer.length && !picked; k++){
        var t = prefer[k];
        var i = work.findIndex(function(d){ return periodToSlot(d.period) === t; });
        if(i >= 0) picked = work.splice(i, 1)[0];
      }
      if(!picked) picked = work.shift() || life.shift();
      if(picked){ assigned[s] = picked; SLOT_OF[picked.id] = s; }
    });
    ASSIGNED = assigned;
  }

  function buildQueue(){
    // 按岗位班次取节点表：wake/bedtime 为开工前/离岗，不计在岗产出
    var ON_SET = ["morning_peak", "forenoon", "noon", "afternoon_low", "evening_peak", "evening", "night", "late_night", "late_dawn"];
    var defs = SHIFT_DEFS[SCHED] || SHIFT_DEFS.day;
    queue = defs.map(function(def){
      var node = { time: def.time, period: def.period, reopen: !!def.reopen, sleep: def.sleep };
      if(def.dslot){ var d = ASSIGNED[def.dslot]; if(d){ node.decision = d; } }
      return node;
    });
    totalNodes = queue.length;
    TOTAL_ON = defs.filter(function(d){ return ON_SET.indexOf(d.period) >= 0; }).length;
  }

  function offStage(period){
    if(period === 'bedtime') return 'bed';
    if(period === 'late_dawn') return 'bed';
    if(period === 'night' || period === 'late_night') return 'home';
    return 'commute';
  }
  // 睡在哪：由人物居住状态推导，兜底为自己的住处
  function sleepPlaceFromSub(sub){
    sub = sub || "";
    if(/宿舍/.test(sub)) return "厂区/单位宿舍床位";
    if(/合租/.test(sub)) return "合租屋的床位";
    if(/与家人同住|家里/.test(sub)) return "和家人一起住的家里";
    if(/独居|租房/.test(sub)) return "自己租的住处";
    return "自己的住处";
  }
  // 按当日工时相对基线预估整晚睡眠：时长 / 质量 / 晨起
  function computeSleep(bHours, hAdj){
    var h = bHours + (hAdj || 0);
    if(h > bHours + 1.5){
      return { dur: "23:10 – 07:20 · 约 6 小时（加了一段班/夜单）", hours: 6.0, quality: "偏短，躺下时已经很晚", morn: "更困，起床缓了好一会儿", short: "躺下时已经很晚" };
    } else if(h > bHours + 0.3){
      return { dur: "00:30 – 07:20 · 约 6 小时 50 分", hours: 6.83, quality: "入睡略晚，质量一般", morn: "略有困意", short: "入睡略晚，质量一般" };
    }
    return { dur: "00:10 – 07:20 · 约 7 小时 10 分", hours: 7.17, quality: "一般，中途被家事打断过一次", morn: "略困，起身缓一会儿才进入状态", short: "睡得还算安稳" };
  }
  var LUNCH_QUALITY = ["闭目缓了缓，回了点精神", "打了个盹，腰腿松下来一截", "没睡踏实，耳边还是吵", "只眯了十来分钟，仍有点乏"];
  function sleepNodeText(slot){
    var sub = (persona && persona.sub) || "";
    if(slot.sleep === 'lunch'){
      var place = (JOB.profile && JOB.profile.lunch) || "歇脚处";
      return "在" + place + "眯了一小会儿，" + LUNCH_QUALITY[rnd(LUNCH_QUALITY.length)] + "。";
    }
    // 夜间睡眠收尾：护士凌晨交班为回家补觉，其余为正常道晚安
    if(SCHED === 'night'){
      return "交完班回到" + sleepPlaceFromSub(sub) + "，拉上帘躺下补觉，把后半夜的乏睡回来。";
    }
    var sp = sleepPlaceFromSub(sub);
    var s = computeSleep(JOB.baseline.hours, hoursDelta);
    return "洗漱完回到" + sp + "躺下，道了声晚安，" + s.short + "。";
  }
  function pickEvent(period){
    // 已收工：按阶段抽取生活片段（离岗路上 → 到家放松 → 睡前），不再产生在岗产出增量
    if(ctx.leave && OFF_POOL.length){
      var st = offStage(period);
      var txtOf = function(x){ return typeof x === 'string' ? x : x.t; };
      var grp = OFF_POOL.filter(function(x){ return (x.stage || 'home') === st; });
      if(!grp.length) grp = OFF_POOL;
      var fresh = grp.filter(function(x){ return offUsed.indexOf(txtOf(x)) < 0; });
      if(fresh.length) grp = fresh;
      var item = grp[rnd(grp.length)];
      offUsed.push(txtOf(item));
      var t = txtOf(item);
      return { t: fillSlots(t), mod: null, flavor: { scene: 'off', stage: st } };
    }
    if(!pools[period]){
      // 未走加班的 late 深夜节点：按普通下班回退到夜间居家/睡前模板，避免空槽兜底
      var eff = (period === "late_night" || period === "late_dawn") && !ctx.overtime ? "night" : period;
      pools[period] = { tpls: (LIB[eff] || []).slice() };
    }
    var p = pools[period];
    var modProb = currentMode === 'event' ? 0.22 : 0.12;
    if(Math.random() < modProb && modPool.length){
      var m;
      if(ctx.rested){
        // 歇过后优先正/中性修饰，避开连续疲劳负面
        var calm = modPool.filter(function(x){ return x.polarity !== 'neg'; });
        var src = calm.length ? calm : modPool;
        m = src[rnd(src.length)];
        modPool.splice(modPool.indexOf(m), 1);
      } else {
        m = modPool.splice(rnd(modPool.length), 1)[0];
      }
      return { t: fillSlots(m.tpl), mod: m, flavor: null };
    }
    if(!p.tpls.length){ return { t: "（该时段事件已抽完，正式版补充库存）", mod: null, flavor: null }; }
    // 在岗/加班状态下跳过纯收工后生活模板（ctx:"life" 归 off 池），避免加班后提前出现到家/买菜
    var cand = p.tpls.filter(function(x){ return eventUsed.indexOf(x.tpl) < 0 && x.ctx !== "life"; });
    if(!cand.length) cand = p.tpls.filter(function(x){ return eventUsed.indexOf(x.tpl) < 0; });
    if(!cand.length) cand = p.tpls;
    var tpl = cand[rnd(cand.length)];
    p.tpls.splice(p.tpls.indexOf(tpl), 1);
    eventUsed.push(tpl.tpl);
    return { t: fillSlots(tpl.tpl), mod: null, flavor: tpl };
  }

  function renderNode(slot){
    var feed = document.getElementById('feed');
    // 两段式夜班：夜间段重新上岗，恢复在岗事件抽取，不再走收工生活池
    if(slot.reopen){ ctx.leave = false; }
    if(slot.decision){
      feed.prepend(buildDecision(slot.decision, slot.time));
      pendingDecision = slot.decision.id;
      pausePlay();
    } else if(slot.sleep){
      // 睡眠节点：午休 / 夜间睡眠收尾，一笔带过，不产生在岗增量
      var snooze = document.createElement('div');
      snooze.className = "tl-node";
      var label = slot.sleep === 'lunch' ? '午休' : '睡眠';
      snooze.innerHTML = '<div class="tl-time">' + slot.time + '</div>' +
        '<div class="tl-body"><h3>' + sleepNodeText(slot) + '</h3>' +
        '<span class="chip">休息 · ' + label + '</span></div>';
      feed.prepend(snooze);
    } else {
      var ev = pickEvent(slot.period);
      if(ev.mod){
        moodDelta += ev.mod.mood || 0; healthDelta += ev.mod.health || 0;
        incomeDelta += ev.mod.income || 0; unitsDelta += ev.mod.units || 0; hoursDelta += ev.mod.hours || 0;
      }
      var node = document.createElement('div');
      node.className = "tl-node";
      var chip = "";
      if(ev.mod){
        var mp = ev.mod.polarity === 'pos' ? 'pos' : (ev.mod.polarity === 'neg' ? 'neg' : '');
        var mv = (ev.mod.income || 0) !== 0 ? '收入 ' + (ev.mod.income > 0 ? '+' : '') + '¥' + ev.mod.income
               : (ev.mod.mood || 0) !== 0 ? '心情 ' + (ev.mod.mood > 0 ? '+' : '') + ev.mod.mood
               : (ev.mod.health || 0) !== 0 ? '健康 ' + (ev.mod.health > 0 ? '+' : '') + ev.mod.health : '状态';
        chip = '<span class="chip ' + mp + '">' + (ev.mod.polarity === 'pos' ? '正向激励' : ev.mod.polarity === 'neg' ? '状态影响' : '中性') + ' · ' + mv + '</span>';
      } else if(ev.flavor && ev.flavor.polarity && ev.flavor.polarity !== 'neutral'){
        chip = '<span class="chip ' + (ev.flavor.polarity === 'pos' ? 'pos' : 'neg') + '">' + (ev.flavor.polarity === 'pos' ? '正向' : '波折') + '</span>';
      }
      node.innerHTML = '<div class="tl-time">' + slot.time + '</div>' +
        '<div class="tl-body"><h3>' + ev.t + '</h3>' + chip + '</div>';
      feed.prepend(node);
    }
    feed.scrollTop = 0;
    updateProgress();
    render();
  }

  function decisionOrder(){
    return DECISION_SLOTS.map(function(s){ return ASSIGNED[s]; }).filter(Boolean);
  }

  function buildDecision(d, slotTime){
    var wrap = document.createElement('div');
    wrap.className = "decision";
    var idx = decisionOrder().indexOf(d) + 1;
    var headTime = slotTime || SLOT_TIME[SLOT_OF[d.id]] || d.time;
    var sel = selected[d.id];
    var btns = d.options.map(function(o, i){
      var disabled = sel != null ? ' disabled' : '';
      var cls = sel === i ? 'choice picked' : 'choice';
      return '<button class="' + cls + '"' + disabled + ' data-d="' + d.id + '" data-i="' + i + '" onclick="choose(\'' + d.id + '\',' + i + ')">' +
             '<span class="mark">' + "①②③"[i] + '</span>' + o.label + '</button>';
    }).join("");
    wrap.innerHTML =
      '<div class="dc-head">决策点 · ' + headTime + '（今日第 ' + idx + ' 次选择）</div>' +
      '<div class="dc-cause">' + fillUnit(d.cause) + '</div>' +
      '<div class="choices">' + btns + '</div>' +
      '<div class="dc-result" id="res-' + d.id + '"></div>';
    return wrap;
  }

  function initQueue(){
    pools = {}; modPool = (JOB.mod || []).slice(); moodDelta = 0; healthDelta = 0;
    incomeDelta = 0; unitsDelta = 0; hoursDelta = 0;
    poolUsed = {}; offUsed = []; eventUsed = [];
    ctx = { leave:false, overtime:false, rested:false };
    // 模式由当天随机决定：小概率带点波折，其余为普通一天，不由人工切换
    currentMode = Math.random() < 0.3 ? 'event' : 'normal';
    var mt = document.getElementById('modeTag');
    if(mt) mt.textContent = currentMode === 'event' ? '今日节奏：带点小波折' : '今日节奏：普通一天';
    pickDecisions(); buildQueue();
    document.getElementById('feed').innerHTML = "";
    pendingDecision = null;
    document.getElementById('btnEnd').hidden = true;
    updateProgress();
  }

  function tick(){
    if(!playing) return;
    if(queue.length === 0){ finishPlay(); return; }
    var slot = queue.shift();
    renderNode(slot);
    if(pendingDecision){ return; }
    timer = setTimeout(tick, SPEED_MS[speedIdx]);
  }
  function togglePlay(){ playing ? pausePlay() : startPlay(); }
  function startPlay(){
    playing = true;
    document.getElementById('btnPlay').textContent = "⏸ 暂停";
    if(!timer) timer = setTimeout(tick, SPEED_MS[speedIdx]);
  }
  function pausePlay(){
    playing = false;
    document.getElementById('btnPlay').textContent = "▶ 播放";
    clearTimeout(timer); timer = null;
  }
  function skipAll(){
    pausePlay();
    while(queue.length){
      var slot = queue.shift();
      if(slot.decision){ applyChoice(slot.decision.id, rnd(slot.decision.options.length)); }
      renderNode(slot); pendingDecision = null;
    }
    finishPlay();
  }
  function finishPlay(){
    pausePlay();
    document.getElementById('btnEnd').hidden = false;
  }
  function updateProgress(){
    // 进度文字已并入节奏标签，不再显示节点 x/y 与走完提示
  }

  function chosenList(){
    return decisionOrder().map(function(d){
      if(selected[d.id] == null) return null;
      var o = d.options[selected[d.id]];
      return { d: d, o: o, dl: o.delta || {}, time: SLOT_TIME[SLOT_OF[d.id]] || d.time };
    }).filter(Boolean);
  }

  function render(){
    var b = JOB.baseline;
    var health = b.health, mood = b.mood, hoursAdj = 0, payHoursAdj = 0, incomeAdj = 0, unitsAdj = 0;
    var isPublic = PUBLIC_BODY.indexOf(JOB.id) >= 0;
    var chosen = chosenList();
    chosen.forEach(function(c){
      health += c.dl.health || 0; mood += c.dl.mood || 0;
      // 休息/身体不适缓一缓类决策不增减在岗工时：人仍在岗，工时照基准算
      var h = (c.d.type === 'rest' || c.d.type === 'health') ? 0 : (c.dl.hours || 0);
      hoursAdj += h;
      // 编制岗加班默认记调休、不发现金；仅选项显式 otPay:true 才计发加班费；非编制岗按现计发
      var payThis = (c.dl.otPay === true) || (!isPublic && c.dl.otPay !== false);
      if(payThis && h > 0) payHoursAdj += h;
      incomeAdj += c.dl.income || 0; unitsAdj += c.dl.units || 0;
    });
    var hAdj = PERSONAL ? PERSONAL.healthAdj : 0, mAdj = PERSONAL ? PERSONAL.moodAdj : 0;
    health = clamp(health + hAdj + healthDelta); mood = clamp(mood + mAdj + moodDelta);
    var uAdj = unitsAdj + unitsDelta, iAdj = incomeAdj + incomeDelta, hAdj = hoursAdj + hoursDelta;
    // 在岗节点进度：起床/收工后节点不计工时与产出，收工后进度自然冻结
    var ON_PERIODS = ["morning_peak", "forenoon", "noon", "afternoon_low", "evening_peak", "late_night", "late_dawn"];
    var onTotal = TOTAL_ON;
    var onLeft = queue.filter(function(n){ return ON_PERIODS.indexOf(n.period) >= 0; }).length;
    var progress = onTotal ? Math.max(0, Math.min(1, (onTotal - onLeft)/onTotal)) : 1;

    // 全天最终值（总结弹窗对照）
    var totalOrders = (b.units || 0) + uAdj;
    // 计件/抽成岗单量按基准比例钳制（0.75~1.2），低基数岗（户/亩/件）不被决策增量顶出离谱单量
    if(JOB.pay.model === 'piece' || JOB.pay.model === 'commission'){
      var baseU = b.units || 1;
      totalOrders = Math.round(Math.max(baseU*0.75, Math.min(baseU*1.2, totalOrders)));
    }
    var totalIncome = dayIncome(JOB.pay, b.units, totalOrders, 1, iAdj, payHoursAdj);
    var totalHours = (b.hours || 0) + hAdj;

    // 收入双口径：正式受雇岗拆分「税前总包(总报酬)」与「到手(扣社保公积金后估算)」；计件/抽成/自雇按当日实收
    var IS_FORMAL = JOB.pay.model === 'salary';
    var EMP_RATE = 0.33;    // 单位综合用工成本：养老16+医疗8+失业0.5+工伤0.4+公积金8（常见区间估算）
    var WORKER_RATE = 0.185; // 个人扣除：养老8+医疗2+失业0.5+公积金8；个税日维度从简、未含专项附加扣除
    var packIncome = IS_FORMAL ? Math.round(totalIncome*(1+EMP_RATE)) : totalIncome;
    var netIncome  = IS_FORMAL ? Math.round(totalIncome*(1-WORKER_RATE)) : totalIncome;

    // 过程侧边栏值（从 0 按已推进进度累计）
    var unitsNow = Math.floor(Math.max(0, (b.units || 0)*progress + uAdj));
    var incomeNow = dayIncome(JOB.pay, b.units, unitsNow, progress, iAdj, payHoursAdj);
    var hoursNow = Math.max(0, (b.hours || 0)*progress + hAdj);

    document.getElementById('dimHealth').textContent = health;
    document.getElementById('barHealth').style.width = health + '%';
    document.getElementById('subHealth').textContent = b.subHealth;
    document.getElementById('dimMood').textContent = mood;
    document.getElementById('barMood').style.width = mood + '%';
    document.getElementById('subMood').textContent = b.subMood;
    document.getElementById('dimIncome').textContent = '¥' + incomeNow;
    document.getElementById('subIncome').textContent = b.incomeSub;
    document.getElementById('dimHours').textContent = hoursNow.toFixed(1) + ' h';
    document.getElementById('subHours').textContent = b.hoursSub + (hoursAdj ? ' · 选择加时 +' + hoursAdj.toFixed(1) + 'h' : '');
    document.getElementById('dimDeliver').textContent = unitsNow + ' ' + (JOB.pay.unitName || '件');
    document.getElementById('subDeliver').textContent = b.deliverSub;

    document.getElementById('anaOrders').textContent = totalOrders + ' ' + (JOB.pay.unitName || '件');
    document.getElementById('refOrders').textContent = (b.units != null ? b.units : '—') + ' ' + (JOB.pay.unitName || '件') + '（中位）';
    document.getElementById('anaOrdersJ').textContent = b.ordersJ;
    document.getElementById('anaDeliver').textContent = b.deliver || '—';
    document.getElementById('anaDeliverJ').textContent = b.deliverJ;

    document.getElementById('traceList').innerHTML = chosen.map(function(c){
      return '<div class="trace-row"><div class="tt">' + c.time + '</div>' +
             '<div class="td"><b>' + c.o.label + '</b> — ' + c.o.result + '</div></div>';
    }).join("");

    var ax = { run:0, rest:0, rush:0, talk:0, alone:0, help:0 };
    chosen.forEach(function(c){
      var a = (c.o.axis) || {};
      Object.keys(ax).forEach(function(k){ ax[k] += a[k] || 0; });
    });

    var VOICES = (JOB && JOB.voices) || {};
    var FALLBACK = {
      help:   {name:"肯替人搭把手的人", sentence:"你愿意在别人难的时候搭把手，今天的分量里有一部分是留给同行的。", soul:"替别人顶下的那一会儿，谁会在你难的时候替你顶一下？"},
      talk:   {name:"会留余地的人", sentence:"你习惯先把话说开，用沟通换掉硬冲，一件事的风险先松了绑。", soul:"你守住的是今天的交付，还是心里那条不想将就的线？"},
      run:    {name:"往前赶的独行人", sentence:"你选择多跑一程，把时间换成产出，身体也被往前推着走。", soul:"多跑的这一程，换回来的是收入，还是被挤掉的自己？"},
      rest:   {name:"把自己也顾住的人", sentence:"你给自己留了喘气的余地，没有把一天拉满，状态收在可控范围。", soul:"今天愿意停下来的这一阵，是偷懒，还是给自己留的一口气？"},
      neutral:{name:"稳稳过完今天的人", sentence:"今天没有特别偏向哪一边，按部就班把该做的做完了。", soul:"这一天的奔波，在多少人生活里只是一个备注？"}
    };
    var vkey = "neutral";
    if(ax.help >= 0.8) vkey = "help";
    else if(ax.talk >= 0.5) vkey = "talk";
    else if(ax.run >= 0.8) vkey = "run";
    else if(ax.rest >= 0.8) vkey = "rest";
    var v = VOICES[vkey] || FALLBACK[vkey];
    var grainName = v.name, grainSentence = v.sentence, soul = v.soul;
    var unitName = JOB.pay.unitName || "件";
    function fillTpl(tpl){
      if(!tpl) return "";
      return tpl.replace(/\{hours\}/g, totalHours.toFixed(1))
        .replace(/\{units\}/g, totalOrders)
        .replace(/\{income\}/g, "¥" + totalIncome)
        .replace(/\{unit\}/g, unitName);
    }
    // 当日处境：加班 / 提前收工 / 疲惫 / 高产 / 低产，供落点句引用
    var dayState = {
      overtime: totalHours > b.hours + 1,
      early: ctx.leave && totalHours < b.hours - 0.5,
      tired: health < 60 || mood < 55,
      busy: totalOrders >= (b.units || 1) * 1.05,
      slack: totalOrders < (b.units || 1) * 0.9
    };
    var line = v.line || v.soul;

    var choiceLabels = chosen.map(function(c){ return c.o.label; }).join("、");
    document.getElementById('reviewSoul').textContent = "「" + fillTpl(line) + "」";
    var tag = document.getElementById('reviewTag');
    if(tag){ tag.textContent = (JOB.name || "") + "的一天"; }

    // 睡眠：按当日工时相对基线判断加时/略晚/正常（与时间线睡眠节点同一口径）
    var s = computeSleep(b.hours, hoursAdj);
    var sub = (persona && persona.sub) || "";
    var sleepPlace = sleepPlaceFromSub(sub);
    var elPlace = document.getElementById('sleepPlace');
    if(elPlace){ elPlace.textContent = sleepPlace; }

    // 个人状态四维对照（健康 / 睡眠 / 收入 / 工时），参考公开口径
    function setText(id, t){ var el = document.getElementById(id); if(el){ el.textContent = t; } }
    var pp = (persona && persona.p) || {};
    var pAge = pp.age || 30, pTier = pp.tier || "二线", pCity = pp.city || "";

    // 健康：参考按年龄段
    var healthRef = pAge >= 45
      ? "45 岁后慢病比例上升；60+ 自评健康较好约 42.7%（中国老龄协会 2021）"
      : "劳动年龄成人自评健康约七成（国家卫生服务调查）";
    var healthJ = health >= 75 ? "状态良好" : (health >= 60 ? "尚可，略有磨损" : "偏累，需休整");
    setText('stHealth', health + " 分");
    setText('refHealth', healthRef);
    setText('stHealthJ', healthJ);

    // 睡眠：城市级权威时长缺失，按所在城市线级挂靠（一线/二线/三线及以下）
    var sleepRefByTier = { "一线": 6.94, "二线": 6.78, "下沉": 7.15 };
    var sleepRefH = sleepRefByTier[pTier] != null ? sleepRefByTier[pTier] : 7.15;
    var sleepRef = pCity + " · " + pTier + "约 " + sleepRefH.toFixed(2) + " h（中国睡眠研究会 2022 白皮书线级口径）";
    var sleepJ = s.hours >= 7.0 ? "基本充足" : (s.hours >= 6.5 ? "一般，略短" : "偏少，偏累");
    setText('stSleep', s.dur);
    setText('refSleep', sleepRef);
    setText('stSleepJ', sleepJ);

    // 收入：对照本岗位满基准日薪，并附同类公开岗位大类折日薪
    var WAGE_CLASS = {
      delivery_rider:   [298, "社会生产服务和生活服务人员"],
      rideshare_driver: [298, "社会生产服务和生活服务人员"],
      restaurant_server:[298, "社会生产服务和生活服务人员"],
      courier:          [298, "社会生产服务和生活服务人员"],
      self_employed_owner:[298, "社会生产服务和生活服务人员"],
      housekeeper:      [298, "社会生产服务和生活服务人员"],
      factory_worker:   [301, "生产制造及有关人员"],
      warehouse_sorter: [301, "生产制造及有关人员"],
      office_clerk:     [357, "办事人员和有关人员"],
      civil_servant:    [357, "办事人员和有关人员"],
      school_teacher:   [567, "专业技术人员"],
      university_teacher:[567, "专业技术人员"],
      software_engineer:[567, "专业技术人员"],
      night_nurse:      [567, "专业技术人员"],
      attending_doctor: [567, "专业技术人员"],
      lawyer:           [567, "专业技术人员"],
      financial_analyst:[567, "专业技术人员"],
      grain_farmer:     [258, "农林牧渔生产人员"]
    };
    var wc = WAGE_CLASS[JOB.id] || [298, "同类岗位"];
    var bt = b.byTier || null;
    var baseIncome = bt ? (bt[pTier] != null ? bt[pTier] : b.income || 0) : (b.income || 0);
    var incomeRef = "本岗位「" + pTier + "」税前应发基准 ¥" + baseIncome + "/日；同类「" + wc[1] + "」折日约 ¥" + wc[0] + "（国家统计局 2025-05）";
    var incomeRatio = baseIncome > 0 ? totalIncome / baseIncome : 1;
    var incomeJ = incomeRatio >= 1.15 ? "超过岗位基准"
      : (incomeRatio >= 0.90 ? "达到岗位基准"
      : (incomeRatio >= 0.70 ? "接近岗位基准" : "低于岗位基准"));
    var incomeBox = IS_FORMAL
      ? '<div class="pack">总包 ¥' + packIncome + '</div><div class="net">到手 ¥' + netIncome + '</div>'
      : '实收 ¥' + totalIncome;
    document.getElementById('stIncome').innerHTML = incomeBox;
    setText('refIncome2', incomeRef);
    setText('stIncomeJ', incomeJ);

    // 工时：对照本岗位基准与全国企业周均口径
    var baseHours = b.hours || 8;
    var hoursRef = "本岗位基准约 " + baseHours.toFixed(1) + " h/日；全国企业周均 49.0 h，折日约 9.8 h（国家统计局 2025-01）";
    var hoursJ = totalHours <= baseHours ? "岗位基准内"
      : (totalHours <= baseHours + 1 ? "略超岗位基准" : "偏长/加班");
    setText('stHours', totalHours.toFixed(1) + " h");
    setText('refHours2', hoursRef);
    setText('stHoursJ', hoursJ);

    chosen.forEach(function(c){
      var res = document.getElementById('res-' + c.d.id);
      if(res){ res.textContent = c.o.result; res.classList.add('show'); }
      document.querySelectorAll('.choice').forEach(function(btn){
        if(btn.dataset.d === c.d.id) btn.classList.toggle('picked', Number(btn.dataset.i) === selected[c.d.id]);
      });
    });

    if(persona){
      document.getElementById('summaryPersona').innerHTML =
        '<div class="role">' + persona.role + '</div><div class="sub">' + persona.sub + '</div>';
    }
    var sketch = "今天你以「" + (persona ? persona.role : JOB.name) + "」过了一天：在线 " + totalHours.toFixed(1) + " 小时，完成 " + totalOrders + " " + unitName + "，收入约 ¥" + totalIncome + "。" + grainSentence;
    if(choiceLabels){ sketch += "这一天依次选了：" + choiceLabels + "。"; }
    sketch += "「" + fillTpl(line) + "」";
    window.__share = {
      persona: persona ? persona.role : JOB.name,
      sub: persona ? persona.sub : "",
      hours: totalHours.toFixed(1), orders: totalOrders, unit: unitName, income: totalIncome,
      health: health, mood: mood, grain: grainName, soul: fillTpl(line),
      tagline: (JOB.name || "") + "的一天", sketch: sketch
    };
  }

  /* ===== 随机抽取 ===== */
  function fillReveal(){
    document.getElementById('revealRole').textContent = persona.role;
    document.getElementById('revealSub').textContent = persona.sub;
    document.getElementById('revealTags').innerHTML = persona.tags.map(function(t){
      return '<span class="tag ' + t[0] + '">' + t[1] + '</span>';
    }).join("");
    document.getElementById('dayRole').textContent = persona.role;
    document.getElementById('daySub').textContent = persona.sub;
  }
  function computePersonal(){
    var p = (persona && persona.p) || null;
    if(!p){ PERSONAL = {incomeFactor:1, regionFactor:1, healthAdj:0, moodAdj:0}; return; }
    // 工龄 -> 收入系数：26-40 高位，两端略低；脑力岗年长不压
    var brain = JOB.id === "software_engineer";
    var ageFactor = p.age <= 25 ? 0.95 : (p.age > 40 ? (brain ? 1.02 : 0.97) : 1.00);
    // 区域基线：按岗位 byTier 与画像所在城市档取缩放，替代旧全局城市系数（每岗独立斜率）
    var bt = (JOB.baseline && JOB.baseline.byTier) || null;
    var tier = p.tier || "二线";
    var regionFactor = 1;
    if(bt){
      var ref = bt["二线"] || bt[tier] || 1;
      regionFactor = (bt[tier] || ref) / ref;
      regionFactor = Math.max(0.7, Math.min(1.45, regionFactor));
    }
    // 健康：年长磨损 + 育儿消耗；性别不单独压健康，女性已婚有娃再轻微体现家庭负担
    var healthAdj = 0;
    if(p.age > 38) healthAdj -= 3;
    if(p.kids >= 1) healthAdj -= 1;
    if(p.gender === "F" && p.kids >= 1) healthAdj -= 1;
    // 心情：有娃略耗，单身略松；女性育儿家庭负担轻微下压（不压收入）
    var moodAdj = 0;
    if(p.kids >= 1){ moodAdj -= 2; if(p.gender === "F") moodAdj -= 1; }
    else { moodAdj += 1; }
    PERSONAL = {incomeFactor: ageFactor, regionFactor: regionFactor, healthAdj: healthAdj, moodAdj: moodAdj};
  }
  function pickJobPersona(){
    var job = DB_JOBS[rnd(DB_JOBS.length)];
    loadJob(job);
    persona = job.persona[rnd(job.persona.length)];
    computePersonal();
  }
  function blindDraw(){
    pickJobPersona();
    fillReveal();
    var card = document.getElementById('revealCard');
    card.classList.remove('flipping'); void card.offsetWidth; card.classList.add('flipping');
    document.getElementById('viewDraw').hidden = true;
    document.getElementById('viewReveal').hidden = false;
  }
  /* ===== 流程 ===== */
  function startDay(){
    document.getElementById('viewReveal').hidden = true;
    document.getElementById('viewDay').hidden = false;
    initQueue();
    render();
    startPlay();
  }
  function endDay(){ render(); document.getElementById('summaryModal').hidden = false; }
  function closeSummary(){ document.getElementById('summaryModal').hidden = true; }
  function restart(){
    document.getElementById('summaryModal').hidden = true;
    document.getElementById('viewDay').hidden = true;
    document.getElementById('viewReveal').hidden = true;
    document.getElementById('viewDraw').hidden = false;
    selected = {}; currentMode = 'normal'; pausePlay();
    cardCanvas = null;
  }
  function applyChoice(id, i){
    if(selected[id] != null) return false;  // 过去即过去，选定不可再改
    selected[id] = i;
    var d = DECISIONS.find(function(x){ return x.id === id; });
    var o = d && d.options[i];
    if(d && o){
      var ax = o.axis || {};
      if(d.type === 'overtime'){
        if(ax.rest) ctx.leave = true;
        if(ax.run) ctx.overtime = true;
      } else if(d.type === 'rest'){
        if(ax.rest) ctx.rested = true;
      } else if(d.type === 'family'){
        // 选择提前离岗回家：后续转收工后语境
        if((o.delta && (o.delta.hours || 0) < 0) || ax.rest) ctx.leave = true;
      }
    }
    return true;
  }
  function choose(id, i){
    if(!applyChoice(id, i)) return;
    if(pendingDecision === id){ pendingDecision = null; startPlay(); }
    render();
  }
  function copySummary(){
    var s = window.__share || {};
    var text = "我在《一日人生体验》里活了一天：" + s.persona +
      "。在线 " + s.hours + " 小时，完成 " + s.orders + " " + s.unit + "，收入约 ¥" + s.income +
      "。今日倾向：" + s.grain + "。" + s.soul;
    var done = function(){ document.getElementById('shareStatus').textContent = "总结文案已复制，可粘贴到分享渠道。"; };
    if(navigator.clipboard && navigator.clipboard.writeText){
      navigator.clipboard.writeText(text).then(done, function(){ fallbackCopy(text); done(); });
    } else { fallbackCopy(text); done(); }
  }
  function fallbackCopy(text){
    var ta = document.createElement('textarea'); ta.value = text; document.body.appendChild(ta);
    ta.select(); try{ document.execCommand('copy'); }catch(e){} document.body.removeChild(ta);
  }
  function placeholder(kind){
    document.getElementById('shareStatus').textContent = "「" + kind + "」为正式版生成入口，原型暂未接入。";
  }

  /* ===== 分享卡 / 当日速写 / 跨端分享 ===== */
  var CARD_FONT = "'PingFang SC','Hiragino Sans GB','Noto Sans SC','Microsoft YaHei',sans-serif";
  var APP_VERSION = 'V0.1.0';
  var APP_MAKER = '老猫出品';
  var cardCanvas = null;

  function cardShare(){ return window.__share || {}; }
  function shareText(){
    var s = cardShare();
    return "我在《一日人生体验》里活了一天：" + s.persona + "。在线 " + s.hours +
      " 小时，完成 " + s.orders + " " + s.unit + "，收入约 ¥" + s.income + "。" +
      (s.grain || "") + "。" + (s.soul || "");
  }
  // 站点干净入口链接（去掉本局 hash 参数）；本地 file:// 环境兜底线上主域
  function siteUrl(){
    if(location.origin && location.origin.indexOf('http') === 0){
      return location.origin + location.pathname;
    }
    return 'https://life-one-day.pages.dev/';
  }
  // 邀请口吻文案：发给朋友，点开直达首屏自己抽着玩
  function inviteText(){
    return "来玩《一日人生体验》：盲选一个人物，换个躯壳把这一天重新活一遍。" + siteUrl();
  }
  function copyText(text){
    if(navigator.clipboard && navigator.clipboard.writeText){
      navigator.clipboard.writeText(text, function(){});
    } else { fallbackCopy(text); }
  }
  function cardStatus(msg){
    var el = document.getElementById('cardStatus');
    if(el){ el.textContent = msg; }
  }
  function rr(c, x, y, w, h, r){
    c.beginPath(); c.moveTo(x + r, y);
    c.arcTo(x + w, y, x + w, y + h, r); c.arcTo(x + w, y + h, x, y + h, r);
    c.arcTo(x, y + h, x, y, r); c.arcTo(x, y, x + w, y, r); c.closePath();
  }
  function wrapText(c, text, x, y, maxW, lineH, maxLines){
    var chars = String(text == null ? "" : text).split(""), line = "", lines = [];
    for(var i = 0; i < chars.length; i++){
      var test = line + chars[i];
      if(c.measureText(test).width > maxW && line){
        lines.push(line); line = chars[i];
        if(lines.length === maxLines) break;
      } else { line = test; }
    }
    if(lines.length < maxLines) lines.push(line);
    lines.forEach(function(ln, idx){ c.fillText(ln, x, y + idx * lineH); });
    return y + lines.length * lineH;
  }
  function buildCardCanvas(){
    var s = cardShare();
    var W = 1080, H = 1350;
    var cv = document.createElement('canvas'); cv.width = W; cv.height = H;
    var c = cv.getContext('2d');
    var INK = '#2b2a26', MUTED = '#7a766c', PAPER = '#fffdf8', GREEN = '#2f6f6a', GOLD = '#c9a24b';

    // 背景暖米
    c.fillStyle = '#f4f1ea'; c.fillRect(0, 0, W, H);

    // 顶部墨绿渐变块（带下圆角）
    var grad = c.createLinearGradient(0, 0, 0, 560);
    grad.addColorStop(0, '#35807a'); grad.addColorStop(1, '#245955');
    c.fillStyle = grad;
    c.beginPath();
    c.moveTo(0, 0); c.lineTo(W, 0); c.lineTo(W, 480);
    c.quadraticCurveTo(W/2, 560, 0, 480); c.closePath(); c.fill();

    // 装饰半透明圆
    c.fillStyle = 'rgba(255,255,255,.08)';
    c.beginPath(); c.arc(930, 90, 150, 0, Math.PI*2); c.fill();
    c.beginPath(); c.arc(120, 420, 110, 0, Math.PI*2); c.fill();
    c.fillStyle = 'rgba(201,162,75,.18)';
    c.beginPath(); c.arc(820, 360, 70, 0, Math.PI*2); c.fill();

    // 品牌标签
    c.fillStyle = 'rgba(255,255,255,.92)'; c.font = '600 28px ' + CARD_FONT;
    c.fillText('一日人生体验', 72, 104);
    c.fillStyle = 'rgba(255,255,255,.55)'; c.font = '21px ' + CARD_FONT;
    c.textAlign = 'right'; c.fillText('LIFE · ONE · DAY', W - 72, 104); c.textAlign = 'left';

    // 角色大字
    c.fillStyle = '#fff'; c.font = '700 56px ' + CARD_FONT;
    var personaLines = wrapText(c, s.persona || '', 72, 200, W - 144, 70, 2);
    // 画像副文
    c.fillStyle = 'rgba(255,255,255,.82)'; c.font = '26px ' + CARD_FONT;
    wrapText(c, s.sub || '', 72, personaLines + 20, W - 144, 38, 2);

    // 指标白卡
    var cardY = 560, cardH = 250;
    c.fillStyle = PAPER; rr(c, 64, cardY, W - 128, cardH, 30); c.fill();
    c.strokeStyle = '#e2dccd'; c.lineWidth = 1.5; c.stroke();
    var cols = [
      { v: (s.hours || '0') + ' h', k: '在线时长' },
      { v: (s.orders || 0) + ' ' + (s.unit || '件'), k: '完成产出' },
      { v: '¥' + (s.income || 0), k: '当日收入' }
    ];
    var colW = (W - 128) / 3;
    cols.forEach(function(col, i){
      var cx = 64 + colW * i;
      c.textAlign = 'center';
      c.fillStyle = INK; c.font = '700 48px ' + CARD_FONT;
      c.fillText(col.v, cx + colW/2, cardY + 112);
      c.fillStyle = MUTED; c.font = '24px ' + CARD_FONT;
      c.fillText(col.k, cx + colW/2, cardY + 158);
      if(i > 0){ c.strokeStyle = '#e2dccd'; c.lineWidth = 1; c.beginPath(); c.moveTo(cx, cardY + 56); c.lineTo(cx, cardY + cardH - 56); c.stroke(); }
    });
    c.textAlign = 'left';

    // 状态条：健康 / 心情
    var pillY = 850;
    var pills = [ { k: '健康', v: s.health }, { k: '心情', v: s.mood } ];
    pills.forEach(function(p, i){
      var px = 64 + i * 240;
      c.fillStyle = '#e6f0ee'; rr(c, px, pillY, 210, 68, 16); c.fill();
      c.fillStyle = GREEN; c.font = '600 24px ' + CARD_FONT;
      c.fillText(p.k, px + 28, pillY + 43);
      c.fillStyle = INK; c.font = '700 28px ' + CARD_FONT;
      c.textAlign = 'right'; c.fillText((p.v == null ? '—' : p.v), px + 182, pillY + 44); c.textAlign = 'left';
    });

    // 金句卡
    var qY = 958, qH = 210;
    c.fillStyle = '#eef4f2'; rr(c, 64, qY, W - 128, qH, 30); c.fill();
    c.fillStyle = GOLD; c.font = '700 52px ' + CARD_FONT;
    c.fillText('“', 92, qY + 78);
    if(s.grain){
      c.fillStyle = GREEN; c.font = '600 26px ' + CARD_FONT;
      c.fillText(s.grain, 164, qY + 76);
    }
    c.fillStyle = INK; c.font = '29px ' + CARD_FONT;
    wrapText(c, s.soul || '', 96, qY + 118, W - 176, 40, 3);

    // 底部 slogan；第二行：回归现实居中，落款同行右下角
    c.fillStyle = MUTED; c.font = '30px ' + CARD_FONT; c.textAlign = 'center';
    c.fillText('换个躯壳，是否会更好……', W/2, 1216);
    c.fillStyle = '#a8a396'; c.font = '25px ' + CARD_FONT;
    c.fillText('体验结束，请回归现实', W/2, 1276);
    c.fillStyle = GOLD; c.font = '600 20px ' + CARD_FONT; c.textAlign = 'right';
    c.fillText(APP_VERSION + ' · ' + APP_MAKER, W - 64, 1276);
    c.textAlign = 'left';
    return cv;
  }
  function ensureCard(){ if(!cardCanvas){ cardCanvas = buildCardCanvas(); } return cardCanvas; }
  function openCard(){
    cardCanvas = buildCardCanvas();
    document.getElementById('cardImg').src = cardCanvas.toDataURL('image/png');
    document.getElementById('cardSketch').textContent = cardShare().sketch || '';
    document.getElementById('cardImgWrap').style.display = 'block';
    document.getElementById('cardTitle').textContent = '今日分享卡';
    document.getElementById('cardModal').hidden = false;
  }
  function openSketch(){
    document.getElementById('cardImgWrap').style.display = 'none';
    document.getElementById('cardTitle').textContent = '当日速写';
    document.getElementById('cardSketch').textContent = cardShare().sketch || '';
    document.getElementById('cardModal').hidden = false;
  }
  function closeCard(){ document.getElementById('cardModal').hidden = true; }
  function saveCard(){
    ensureCard();
    cardCanvas.toBlob(function(b){
      if(!b){ cardStatus('图片生成失败，请重试'); return; }
      var a = document.createElement('a');
      a.href = URL.createObjectURL(b); a.download = '一日人生体验.png';
      document.body.appendChild(a); a.click(); document.body.removeChild(a);
      setTimeout(function(){ URL.revokeObjectURL(a.href); }, 1000);
      cardStatus('图片已保存到本地；进微信/微博后从相册选择发送。');
    });
  }
  function shareWeibo(){
    var url = siteUrl();
    var title = encodeURIComponent(inviteText());
    window.open('https://service.weibo.com/share/share.php?url=' + encodeURIComponent(url) + '&title=' + title, '_blank');
    cardStatus('已打开发博页，邀请文案与链接已带入，可编辑后发布。');
  }
  function copyShareText(){
    copyText(shareText());
    cardStatus('文案已复制，可粘贴到微信/微博；图片请先保存。');
  }
  function fallbackShare(text){
    copyText(text);
    cardStatus('当前环境不支持直接唤起分享：文案已复制，图片请先保存，再手动粘贴到微信/微博。');
  }
  function shareNative(){
    var text = inviteText(), nav = navigator;
    if(!nav.share){ fallbackShare(text); return; }
    var doShare = function(files){
      var payload = { title: '一日人生体验', text: text };
      if(files && nav.canShare && nav.canShare({ files: files })){ payload.files = files; }
      nav.share(payload).then(function(){ cardStatus('已调起系统分享面板。'); }).catch(function(err){
        if(err && err.name === 'AbortError'){ return; }
        fallbackShare(text);
      });
    };
    ensureCard();
    cardCanvas.toBlob(function(b){
      if(b){ doShare([new File([b], 'day-card.png', { type: 'image/png' })]); }
      else { doShare(null); }
    });
  }

  function copyInviteLink(){
    copyText(inviteText());
    cardStatus('邀请链接已复制；发给朋友，点开就能自己抽一局。');
  }

  document.getElementById('speedBar').addEventListener('click', function(e){
    var b = e.target.closest('button'); if(!b) return;
    speedIdx = Number(b.dataset.s);
    document.querySelectorAll('#speedBar button').forEach(function(x){ x.classList.toggle('on', x===b); });
  });
</script>
"""

with open(HTML, encoding="utf-8") as f:
    html = f.read()

html = re.sub(r"<script>.*?</script>", lambda m: JS.replace("__JOBS__", jobs_json), html, count=1, flags=re.S)

# 视图文案更新：副标题、规则、总结对照行标签与来源
html = html.replace(
  "<p>盲选人物 → 时间线逐步推进 → 弹窗总结；示例岗位为外卖骑手（演示数据，非真实人物）。</p>",
  "<p>盲选岗位与人物 → 时间线逐步推进 → 弹窗总结；当前内置 " + str(len(db['jobs'])) + " 个岗位，演示数据，非真实人物。</p>")
html = html.replace(
  '<li><b>薪资模型</b><span>计件（骑手/出租）0 起按单/里程累计，出租先扣份子钱油钱、当日可能为负；月薪制含固定基薪按日折算。本示例骑手为计件，收入从 0 累计。</span></li>',
  '<li><b>薪资模型</b><span>计件 0 起按单/件累计；抽成/租金先扣成本、当日可能为负；日结按出勤结算；月薪制含固定基薪按日折算。基薪参照公开统计，加班/提成/计件另叠加。</span></li>')
html = html.replace(
  '<div class="ana-row"><div class="k">完成单量</div><div class="v" id="anaOrders">32 单</div><div class="b">同行中位约 30 单/日（调研口径）</div><div class="j" id="anaOrdersJ">中位偏上</div></div>',
  '<div class="ana-row"><div class="k">产出量</div><div class="v" id="anaOrders">—</div><div class="b">对照同岗位公开区间估算</div><div class="j" id="anaOrdersJ">—</div></div>')
html = html.replace(
  '<p class="ana-src">基准来源：美团/饿了么公开报告、媒体骑手调研、农民工监测报告；个体数值为行业区间估算。</p>',
  '<p class="ana-src">基准来源：国家统计局私营单位分行业年平均工资、时间利用调查、农民工监测报告；基薪按公开口径折算，加班/提成/计件/租金能耗按岗位情景叠加，个体数值为区间估算，非精确统计。</p>')
html = html.replace('<div class="val" id="dimDeliver">32 单</div>', '<div class="val" id="dimDeliver">—</div>')

with open(HTML, "w", encoding="utf-8") as f:
    f.write(html)
print("index.html rebuilt, jobs:", len(db['jobs']))
