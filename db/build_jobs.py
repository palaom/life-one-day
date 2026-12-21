# -*- coding: utf-8 -*-
"""6 岗位模板槽位数据：骨架句式 + 岗位短语库 + 薪酬模型参数。
事件/决策由前端引擎运行时拼装；基准数字参照公开统计区间，加班/提成/计件/租金按岗位叠加。
模板槽位：{action} 动作 {place} 地点 {pos} 正向反应 {neg} 负向反应 {detail} 细节 {unit} 交付单位。"""
import json, os, re
import cities

DB = os.path.join(os.path.dirname(__file__), "jobs-db.json")

# 班次：early 凌晨早班 / day 常规白班 / late 晚型加班 / night 夜班跨午夜
SHIFT_MAP = {
    "delivery_rider": "day",
    "rideshare_driver": "day",
    "restaurant_server": "day",
    "courier": "early",
    "factory_worker": "day",
    "office_clerk": "day",
    "civil_servant": "day",
    "school_teacher": "day",
    "software_engineer": "late",
    "self_employed_owner": "early",
    "warehouse_sorter": "early",
    "night_nurse": "night",
    "attending_doctor": "day",
    "lawyer": "day",
    "financial_analyst": "late",
    "university_teacher": "day",
    "grain_farmer": "early",
    "housekeeper": "day",
}

# 城市分布类别：siphon 虹吸（中高薪/资源型，一线+省会）/ flow 流动型（三档无序）/ local 扎根型（下沉固定）
JOB_CLASS = {
    "software_engineer": "siphon", "financial_analyst": "siphon", "lawyer": "siphon",
    "attending_doctor": "siphon", "university_teacher": "siphon",
    "delivery_rider": "flow", "rideshare_driver": "flow", "restaurant_server": "flow",
    "courier": "flow", "warehouse_sorter": "flow", "housekeeper": "flow", "factory_worker": "flow",
    "night_nurse": "flow", "civil_servant": "flow", "office_clerk": "flow",
    "grain_farmer": "local", "school_teacher": "local", "self_employed_owner": "local",
}

# 区域基线分组：二线为基准，一线/下沉按岗位大类斜率推（依据统计局分区域分岗位年平均工资）
TIER_GROUP = {
    "software_engineer": "high_value", "financial_analyst": "high_value", "lawyer": "high_value",
    "attending_doctor": "high_value",
    "university_teacher": "prof_service", "school_teacher": "prof_service", "night_nurse": "prof_service",
    "office_clerk": "admin", "civil_servant": "admin",
    "delivery_rider": "life_service", "rideshare_driver": "life_service", "restaurant_server": "life_service",
    "courier": "life_service", "self_employed_owner": "life_service", "housekeeper": "life_service",
    "factory_worker": "production", "warehouse_sorter": "production",
    "grain_farmer": "farm",
}
# [一线/二线, 下沉/二线]
TIER_SLOPE = {
    "high_value":     [1.45, 0.72],
    "prof_service":   [1.30, 0.78],
    "admin":          [1.20, 0.80],
    "life_service":   [1.15, 0.82],
    "production":     [1.10, 0.85],
    "farm":           [1.00, 0.80],
}

# 薪酬校准覆盖表（二线税前总包口径，年包=日基准×261；依据 2024 统计局分行业/分岗位年均）。
# 正式受雇岗含 annualBonus（年终绩效/津贴，按 261 个工作日摊入日基准）；计件/抽成/自雇/临时岗不加。
# pay 字段与原 dict 合并，仅覆盖数值；income 对齐到满基准日薪。
PAY_FIX = {
    # —— salary 正式岗（含年终绩效，按 261 工作日摊入日基准） ——
    "software_engineer": {"pay": {"baseMonthly": 16500, "annualBonus": 37000, "baseHours": 10.0, "baseUnits": 3, "baseIncome": 900}, "income": 900, "incomeSub": "日基准约 ¥900（月薪+年终绩效折算）+ 加班"},
    "financial_analyst": {"pay": {"baseMonthly": 13500, "annualBonus": 33000, "baseHours": 10.0, "baseUnits": 10, "baseIncome": 747}, "income": 747, "incomeSub": "日基准约 ¥747（月薪+年终绩效折算）+ 绩效"},
    "attending_doctor":  {"pay": {"baseMonthly": 11500, "annualBonus": 26000, "baseHours": 9.5, "baseUnits": 12, "baseIncome": 628}, "income": 628, "incomeSub": "日基准约 ¥628（月薪+年终绩效折算）+ 值班"},
    "university_teacher":{"pay": {"baseMonthly": 8000, "annualBonus": 19000, "baseHours": 8.5, "baseUnits": 8, "baseIncome": 441}, "income": 441, "incomeSub": "日基准约 ¥441（月薪+年终绩效折算）+ 教研"},
    "school_teacher":    {"pay": {"baseMonthly": 7800, "annualBonus": 16000, "baseHours": 8.5, "baseUnits": 15, "baseIncome": 420}, "income": 420, "incomeSub": "日基准约 ¥420（月薪+年终绩效折算）"},
    "night_nurse":       {"pay": {"baseMonthly": 7800, "annualBonus": 16000, "baseHours": 10.0, "baseUnits": 18, "baseIncome": 420}, "income": 420, "incomeSub": "日基准约 ¥420（月薪+年终绩效折算）+ 夜班补贴"},
    "civil_servant":     {"pay": {"baseMonthly": 7500, "annualBonus": 14000, "baseHours": 8.0, "baseUnits": 12, "baseIncome": 398}, "income": 398, "incomeSub": "日基准约 ¥398（月薪+年终绩效折算）"},
    "office_clerk":      {"pay": {"baseMonthly": 6500, "annualBonus": 11000, "baseHours": 8.0, "baseUnits": 15, "baseIncome": 341}, "income": 341, "incomeSub": "日基准约 ¥341（月薪+年终绩效折算）"},
    # —— salary 一线/餐饮岗（无年终） ——
    "restaurant_server": {"pay": {"baseMonthly": 4800, "baseHours": 9.0, "baseUnits": 12, "baseIncome": 221}, "income": 221, "incomeSub": "日底薪约 ¥221 + 翻台提成"},
    "factory_worker":    {"pay": {"baseMonthly": 6900, "baseHours": 10.0, "baseUnits": 800, "baseIncome": 317}, "income": 317, "incomeSub": "日底薪约 ¥317 + 加班费"},
    # —— piece 计件岗（无年终） ——
    "delivery_rider":  {"pay": {"perUnit": 7.5, "baseUnits": 32, "baseHours": 8.2, "baseIncome": 240}, "income": 240, "incomeSub": "计件 0 起累计，单价约 ¥7.5/单"},
    "courier":         {"pay": {"baseSalary": 2600, "perUnit": 1.4, "baseUnits": 150, "baseHours": 9.0, "baseIncome": 330}, "income": 330, "units": 150, "incomeSub": "底薪折日约 ¥120 + 计件 ¥1.4/件"},
    "warehouse_sorter":{"pay": {"perUnit": 1.0, "baseUnits": 260, "baseHours": 8.0, "baseIncome": 260}, "income": 260, "incomeSub": "计件 0 起累计，约 ¥1.0/件"},
    "housekeeper":     {"pay": {"perUnit": 59, "baseUnits": 4, "baseHours": 8.0, "baseIncome": 236}, "income": 236, "incomeSub": "计件 0 起累计，约 ¥59/户"},
    # —— commission 抽成岗（无年终） ——
    "rideshare_driver": {"pay": {"gross": 541, "commissionRate": 0.22, "rental": 130, "energy": 70, "baseUnits": 28, "baseHours": 9.5, "baseIncome": 222}, "income": 222, "incomeSub": "无底薪 · 流水抽成后 − 租金/能耗"},
}

def enrich_persona(job):
    jid = job.get("id", "")
    cls = JOB_CLASS.get(jid, "flow")
    for i, p in enumerate(job.get("persona", [])):
        role = [x.strip() for x in p["role"].split("·")]
        gender = "F" if any("女" in x for x in role) else "M"
        age = 0
        for x in role:
            am = re.search(r"(\d+)", x)
            if am:
                age = int(am.group(1)); break
        legacy = role[-1] if role else ""
        city, tier = cities.assign_class(cls, jid + "#" + str(i))
        if role:
            role[-1] = city
            p["role"] = " · ".join(role)
        sub = p.get("sub", "")
        kids = 2 if "两个" in sub else (1 if ("一个" in sub and ("子女" in sub or "孩子" in sub or "娃" in sub)) else 0)
        edu = next((e for e in ["初中", "中专", "高中", "大专", "本科", "硕士"] if e in sub), "")
        p["p"] = {"age": age, "gender": gender, "city": city,
                  "tier": tier, "kids": kids, "edu": edu}


JOBS = [
    # ==================== 1. 外卖骑手（计件，0 起累计） ====================
    {
        "id": "delivery_rider",
        "name": "外卖骑手",
        "cat": "4-02",
        "pay": {"model": "piece", "perUnit": 6.0, "unitName": "单", "baseUnits": 32,
                "baseHours": 8.2, "baseIncome": 192, "deduct": 0},
        "persona": [
            {"role": "外卖骑手 · 男 · 28 岁 · 北京", "sub": "外地来京 · 高中/中专 · 已婚 · 一个学龄前子女 · 租房",
             "tags": [["stat", "统计：性别/年龄/区域/城乡/行业/教育"], ["prob", "概率：婚姻/子女/迁移"], ["scene", "情景：路况/反馈/事件"]]},
            {"role": "外卖骑手 · 女 · 34 岁 · 上海", "sub": "未婚 · 独居 · 租房 · 高中",
             "tags": [["stat", "统计：性别/年龄/区域/城乡/行业/教育"], ["prob", "概率：婚姻/迁移"], ["scene", "情景：路况/反馈/事件"]]},
            {"role": "外卖骑手 · 男 · 41 岁 · 成都", "sub": "已婚 · 两个孩子 · 与家人同住 · 初中",
             "tags": [["stat", "统计：性别/年龄/区域/城乡/行业/教育"], ["prob", "概率：婚姻/子女"], ["scene", "情景：路况/反馈/事件"]]}
        ],
        "baseline": {
            "health": 70, "mood": 66, "hours": 8.2, "income": 192, "units": 32, "deliver": "准时率约 90%",
            "subHealth": "身体尚可，略有疲劳", "subMood": "平稳，小有顺心",
            "incomeSub": "计件 0 起累计，单价约 ¥6/单", "hoursSub": "在线时长累计", "deliverSub": "准时率约 90%",
            "ordersJ": "中位偏上", "hoursJ": "略高于多数", "incomeJ": "计件区间内", "deliverJ": "交付平稳",
            "conclude": "单量处于中位偏上，在线时长略高于多数同行；收入靠单量逐单累计，当天节奏平稳，没有明显过载。",
            "eval": "千万骑手里普通的一天：路线重复、等待占去不少时间，单价比前几年低了些，收入得靠单量一点点堆出来。"
        },
        "profile": {
            "workForm": "流动跑腿", "coopDensity": "中", "coopForm": "顺路帮带单", "lunch": "电动车上、路边阴凉处",
            "pressure": "超时送达与好评", "social": "顾客、同行", "bodyLoad": "骑行动作"
        },
        "voices": {
            "help": {"name": "肯搭把手的跑腿人", "sentence": "顺路上多捎一口、多等一步，你和这条线上的人都互相让着。", "soul": "今天多跑的这一趟，下回谁在路口替你搭把手？", "line": "今天顺路多捎了这一口，{units} 单里有一程是替同行顶的；这条线上互相让出来的人情，下回未必还得还。"},
            "talk": {"name": "先把话说开的人", "sentence": "遇到催单和误会，你先开口说明路况，把硬冲换成商量。", "soul": "这一单的时间，是沟通争回来的，还是一路赶出来的？", "line": "遇到催单和误会，你先把话说开，{units} 单的时间是沟通争回来的，没有全靠一路硬赶。"},
            "run": {"name": "往前赶的跑腿人", "sentence": "你把时间压在路线和单量上，身体跟着车轮往前推。", "soul": "多赶的这几单，换成了单价，还是被挤掉的自己？", "line": "今天在线 {hours} 小时、送了 {units} 单，时间压在路线和单量上，身体也跟着车轮往前推了一截。"},
            "rest": {"name": "留得住气的人", "sentence": "低峰里你肯停下来歇一口，没有把在线时长拉满。", "soul": "这一阵歇脚，是喘口气，还是怕明天蹬不动？", "line": "低峰里你肯停下来歇一口，{units} 单没有拉满，状态还收在自己手里。"},
            "neutral": {"name": "稳稳跑完一天的跑腿人", "sentence": "按路线把今天的单送完，不快也不慢。", "soul": "你跑过的这些楼道，在多少人手机里只是一条已送达？", "line": "按路线跑完今天 {units} 单，不快也不慢，和这座城市里多数跑腿的一天差不多。"}
        },
        "events": {
            "pool": {
                "action": ["绑紧护膝", "检查头盔", "给车链条上油", "擦了擦车把", "核对餐品尾号", "把雨衣塞进尾箱"],
                "place": ["楼下楼道", "路口", "小区门口", "商家出餐口", "写字楼楼下", "商场台阶"],
                "env": ["天有点凉", "刚下过雨", "风不大", "出着太阳", "路面有点湿", "天色擦黑"],
                "body": ["有点乏", "精神不错", "腿有点酸", "手腕发僵", "脑子还清醒"],
                "pos": ["老板娘多给了半勺咸菜", "顾客接过餐时道了谢", "保安帮着开了单元门", "顺路两单方向相同", "一位顾客主动给了好评", "订单连成串少跑冤枉路"],
                "neg": ["被旁边电动车别了一下", "商家出餐一等再等", "顾客语气不好", "餐品有点撒漏", "低峰空车转了两圈"]
            },
            "slots": {
                "wake": [
                    {"tpl": "闹钟响第二遍才起，{body}，轻手轻脚出的门。", "polarity": "neutral"},
                    {"tpl": "楼下早餐店刚开锅，老板娘认出你。", "polarity": "neutral"},
                    {"tpl": "{pos}", "polarity": "pos"},
                    {"tpl": "{place}，你{action}。", "polarity": "neutral"},
                    {"tpl": "手机弹出天气提示，{env}。", "polarity": "neutral"},
                    {"tpl": "昨晚睡得晚，起床还有点发懵，在楼道站了会儿。", "polarity": "neg", "delta": {"health": -2}},
                    {"tpl": "出门前{action}，{env}。", "polarity": "neutral"}
                ],
                "morning_peak": [
                    {"tpl": "路口碰到同站骑手，并排骑了一段，聊了聊昨天的单。", "polarity": "neutral"},
                    {"tpl": "早高峰写字楼方向单密，{place}排了人。", "polarity": "neutral"},
                    {"tpl": "商家出餐慢，你在门口又等了会儿。", "polarity": "neg"},
                    {"tpl": "顺路两个小区方向相同，一趟带了两单。", "polarity": "pos"},
                    {"tpl": "导航播报一段拥堵，提前绕开主路。", "polarity": "neutral"},
                    {"tpl": "{place}，你{action}。", "polarity": "neutral"}
                ],
                "forenoon": [
                    {"tpl": "顾客备注放门口别敲门，按备注放好拍了照。", "polarity": "neutral"},
                    {"tpl": "楼道碰见拎菜回来的阿姨，侧身让你先过。", "polarity": "neutral"},
                    {"tpl": "电梯挤得满，扛着餐盒走了半层楼梯。", "polarity": "neutral"},
                    {"tpl": "{env}，过路口减速绕开井盖。", "polarity": "neutral"},
                    {"tpl": "{pos}", "polarity": "pos"},
                    {"tpl": "商家打错餐，你核对尾号又回去换。", "polarity": "neg"}
                ],
                "noon": [
                    {"tpl": "午高峰订单连成串，两个小区方向顺路带上。", "polarity": "neutral"},
                    {"tpl": "写字楼电梯要等三轮，你选了楼梯。", "polarity": "neutral"},
                    {"tpl": "餐品有点撒漏，你擦了擦外包装递过去。", "polarity": "neg"},
                    {"tpl": "{pos}", "polarity": "pos"},
                    {"tpl": "出餐口排队，报尾号等了会儿。", "polarity": "neutral"},
                    {"tpl": "手里几单时间都紧，脑里先排了顺序。", "polarity": "neutral"}
                ],
                "afternoon_low": [
                    {"tpl": "{place}吃饭，旁边骑手一起刷手机等单。", "polarity": "neutral"},
                    {"tpl": "换了块满电电池，顺手{action}。", "polarity": "neutral"},
                    {"tpl": "便利店买水，老板说今天第二瓶半价。", "polarity": "neutral"},
                    {"tpl": "{place}歇了十分钟，{body}。", "polarity": "neutral"},
                    {"tpl": "翻了翻家庭群，听了眼孩子发的语音。", "polarity": "pos"},
                    {"tpl": "低峰单稀疏，骑着空车转了两圈。", "polarity": "neg"}
                ],
                "evening_peak": [
                    {"tpl": "天黑得早，开了车灯，路口电动车比白天多。", "polarity": "neutral"},
                    {"tpl": "晚市订单密，两个小区顺路带上。", "polarity": "neutral"},
                    {"tpl": "{pos}", "polarity": "pos"},
                    {"tpl": "暴雨预警弹出，看了眼天色提前找避雨点。", "polarity": "neg"},
                    {"tpl": "下班潮电梯等三轮，你选楼梯。", "polarity": "neutral"},
                    {"tpl": "站长在群里问要不要延长在线。", "polarity": "neutral"}
                ],
                "evening": [
                    {"tpl": "街边饭馆飘出香味，你还没吃晚饭。", "polarity": "neutral"},
                    {"tpl": "接了两单方向相反，来回多跑了路。", "polarity": "neg"},
                    {"tpl": "路灯一格格往后退，骑得放松些。", "polarity": "neutral"},
                    {"tpl": "碰见老顾客，聊了两句天气。", "polarity": "neutral"},
                    {"tpl": "看了眼今日流水，盘算够不够这个月开销。", "polarity": "neutral"},
                    {"tpl": "{env}，眯着眼骑过路口。", "polarity": "neutral"}
                ],
                "night": [
                    {"tpl": "夜单不多，路上人少，骑得快了些。", "polarity": "neutral"},
                    {"tpl": "收工路过夜市，灯还亮着。", "polarity": "neutral"},
                    {"tpl": "接到一单送小区，顾客下楼取餐。", "polarity": "neutral"},
                    {"tpl": "夜风吹过来，膝盖有点发酸。", "polarity": "neg", "delta": {"health": -2}},
                    {"tpl": "给家里回了条语音，说快到家了。", "polarity": "neutral", "ctx": "life"}
                ],
                "bedtime": [
                    {"tpl": "到家孩子已经睡了，爱人留了灯和热饭。", "polarity": "pos"},
                    {"tpl": "洗脚时揉了揉膝盖，酸了一天。", "polarity": "neutral"},
                    {"tpl": "把今天流水记在小本子上。", "polarity": "neutral"},
                    {"tpl": "刷手机看到同行讨论单价又降了。", "polarity": "neg"},
                    {"tpl": "洗了把脸，躺下时眼皮发沉。", "polarity": "neutral"},
                    {"tpl": "定好明天闹钟，检查了一遍头盔。", "polarity": "neutral"}
                ],
                "off": [
                    {"stage": "commute", "t": "关掉接单软件，顺着晚风往住处骑，路上的车少了些。"},
                    {"stage": "commute", "t": "路边小店吃了碗热面，胃里暖过来。"},
                    {"stage": "home", "t": "回到出租屋，把头盔护膝一件件卸下。"},
                    {"stage": "home", "t": "冲掉一天的灰，工服挂到通风处。"},
                    {"stage": "home", "t": "瘫在椅子上刷了会儿手机，腿终于不用蹬了。"},
                    {"stage": "bed", "t": "给家里报了声平安，躺下揉了揉腿。"},
                    {"stage": "bed", "t": "洗完澡定好闹钟，把明天要带的袋子备好。"}
                ]
            }
        },
        "mod": [
            {"tpl": "顺路单连成片，少跑不少冤枉路。", "polarity": "pos", "cause": False, "mood": 4, "health": 2, "level": "scene"},
            {"tpl": "顾客主动给了好评，心里舒服一截。", "polarity": "pos", "cause": False, "mood": 6, "health": 0, "level": "scene"},
            {"tpl": "今天单量稳，提前完成目标。", "polarity": "pos", "cause": False, "mood": 3, "health": 1, "level": "scene"},
            {"tpl": "热心保安帮着开了单元门，少等一趟。", "polarity": "pos", "cause": False, "mood": 3, "health": 0, "level": "scene"},
            {"tpl": "雨前跑完几单，没被淋着。", "polarity": "pos", "cause": False, "mood": 2, "health": 1, "level": "scene"},
            {"tpl": "被旁边电动车别了一下，心里不痛快。", "polarity": "neg", "cause": True, "mood": -5, "health": 0, "level": "scene"},
            {"tpl": "商家出餐慢，一等再等，超时风险上来。", "polarity": "neg", "cause": True, "mood": -4, "health": -1, "level": "scene"},
            {"tpl": "顾客误会投诉，解释了半天。", "polarity": "neg", "cause": True, "mood": -6, "health": -1, "level": "scene"},
            {"tpl": "长时间骑车，膝盖和手腕发僵。", "polarity": "neg", "cause": True, "mood": 0, "health": -3, "level": "scene"},
            {"tpl": "赶时间闯了个黄灯，心里后怕。", "polarity": "neg", "cause": True, "mood": -3, "health": -1, "level": "scene"},
            {"tpl": "等红灯时看了眼路况和消息群。", "polarity": "neutral", "cause": False, "mood": 0, "health": 0, "level": "scene"},
            {"tpl": "顺手整理了尾箱里的雨衣和袋子。", "polarity": "neutral", "cause": False, "mood": 0, "health": 0, "level": "scene"},
            {"tpl": "记了一笔今天的里程和单量。", "polarity": "neutral", "cause": False, "mood": 0, "health": 0, "level": "scene"},
            {"tpl": "和同站骑手交换了片区域的路况。", "polarity": "neutral", "cause": False, "mood": 0, "health": 0, "level": "scene"},
            {"tpl": "一单超时被判超时，配送费扣了几块。", "polarity": "neg", "cause": True, "mood": -2, "health": 0, "income": -3, "level": "scene"},
            {"tpl": "餐品撒漏被顾客给了差评，小额扣款。", "polarity": "neg", "cause": True, "mood": -3, "health": 0, "income": -4, "level": "scene"},
            {"tpl": "路边长椅靠了十分钟，腿缓过来一截。", "polarity": "pos", "cause": False, "mood": 2, "health": 2, "level": "scene"}
        ],
        "decisions": [
            {"id": "r1", "type": "task_conflict", "period": "noon", "time": "11:52",
             "cause": "老小区电梯排队，两{unit}同时有超时风险。你怎么处理？",
             "options": [
                {"label": "先送离电梯近的一单", "result": "近单保住，远单超时扣 ¥3；晚高峰前重新压回节奏。", "delta": {"mood": -8, "health": -4, "hours": 0, "income": -3, "units": 0}, "axis": {"rush": 1, "alone": 1}},
                {"label": "两单都等电梯", "result": "两单先后超时，扣除配送费并收到差评提示。", "delta": {"mood": -14, "health": -7, "hours": 0, "income": -10, "units": 0}, "axis": {"alone": 1}},
                {"label": "打电话联系顾客说明", "result": "提前沟通，两单协商延后，一位顾客表示理解。", "delta": {"mood": -4, "health": -2, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "help": 1}}
             ]},
            {"id": "r2", "type": "customer", "period": "noon", "time": "12:10",
             "cause": "顾客嫌送慢了，在楼下语气不好，当着邻居说了你两句。",
             "options": [
                {"label": "先道歉把路况说清", "result": "把等待和路况讲明白，顾客态度缓和下来。", "delta": {"mood": 2, "health": -1, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "help": 1}},
                {"label": "按规则不与争执", "result": "默默听完，把情绪压下，继续跑下一单。", "delta": {"mood": -4, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"alone": 1}},
                {"label": "报备平台等判定", "result": "记录情况提交后台，由平台介入核实。", "delta": {"mood": -2, "health": 0, "hours": 0, "income": -2, "units": 0}, "axis": {"talk": 1}}
             ]},
            {"id": "r3", "type": "coop", "period": "afternoon_low", "time": "15:00",
             "cause": "同站骑手爆单忙不过来，请求你帮带顺路两单。",
             "options": [
                {"label": "帮带两单", "result": "替他分担了两趟，对方记下人情，自己也多跑一截。", "delta": {"mood": 5, "health": -2, "hours": 0.5, "income": 0, "units": 1}, "axis": {"help": 1}},
                {"label": "婉拒先跑自己的", "result": "顾不上别人，先保住自己的单量节奏。", "delta": {"mood": -1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"alone": 1}},
                {"label": "只挑最近的搭一手", "result": "挑最近的一单顺路带上，其余让他自己安排。", "delta": {"mood": 2, "health": -1, "hours": 0.3, "income": 0, "units": 1}, "axis": {"run": 0.5, "help": 1}}
             ]},
            {"id": "r4", "type": "fault", "period": "evening_peak", "time": "18:20",
             "cause": "车胎扎了/电瓶报警，没法继续骑，手头还有两单。",
             "options": [
                {"label": "就近换电补胎", "result": "停下来处理车况，耽误了几单的时间。", "delta": {"mood": -2, "health": -2, "hours": 0.5, "income": -5, "units": 0}, "axis": {"rush": 1}},
                {"label": "推到路边求助", "result": "问附近骑手或维修点，等人搭把手。", "delta": {"mood": -2, "health": -2, "hours": 0.3, "income": -3, "units": 0}, "axis": {"talk": 1, "help": 1}},
                {"label": "先推完手头一单", "result": "坚持把手里餐送到，再回来处理车。", "delta": {"mood": -3, "health": -4, "hours": 0, "income": -2, "units": 0}, "axis": {"alone": 1, "run": 1}}
             ]},
            {"id": "r5", "type": "health", "period": "forenoon", "time": "10:30",
             "cause": "一早胃里不舒服/腰发酸，还撑得住，但状态往下掉。",
             "options": [
                {"label": "咬牙继续跑", "result": "带病上线，硬撑着接单，身体又往下掉一截。", "delta": {"mood": -2, "health": -6, "hours": 0, "income": 0, "units": 1}, "axis": {"alone": 1, "run": 1}},
                {"label": "找地方歇会儿买药", "result": "缓一阵再跑，少接几单，状态稳住些。", "delta": {"mood": 1, "health": 2, "hours": 0, "income": 0, "units": -1}, "axis": {"rest": 1}},
                {"label": "和站长报备减单", "result": "说明身体情况，排轻一点的线路。", "delta": {"mood": 0, "health": 1, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "help": 1}}
             ]},
            {"id": "r6", "type": "family", "period": "morning_peak", "time": "08:40",
             "cause": "家里来电话，孩子/老人有点事，需要你回去一趟。",
             "options": [
                {"label": "先跑完早高峰再回", "result": "挂了电话继续跑，心里一直惦记着家里。", "delta": {"mood": -3, "health": -1, "hours": 0, "income": 0, "units": 0}, "axis": {"alone": 1, "run": 1}},
                {"label": "请家人先照看", "result": "电话里交代清楚，请家人先顶着，晚点再联系。", "delta": {"mood": -1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "help": 1}},
                {"label": "下线回去处理", "result": "当天提前收工回家，少跑一段，收入也少一截。", "delta": {"mood": 1, "health": 0, "hours": -2, "income": -20, "units": -3}, "axis": {"rest": 1, "help": 1}}
             ]},
            {"id": "r7", "type": "pressure", "period": "evening_peak", "time": "18:40",
             "cause": "站长在群里催今晚冲单量，在线排名一个劲往前赶。",
             "options": [
                {"label": "跟着冲一波", "result": "多接晚市尾单冲排名，身体透支一截。", "delta": {"mood": -2, "health": -5, "hours": 2.0, "income": 0, "units": 4}, "axis": {"run": 1, "rush": 1}},
                {"label": "按自己节奏来", "result": "不被排名推着走，跑到自己的量就收。", "delta": {"mood": 0, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "和站长说明状态", "result": "沟通今天身体和节奏，不硬扛着冲。", "delta": {"mood": 1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1}}
             ]},
            {"id": "r8", "type": "rule", "period": "noon", "time": "12:20",
             "cause": "为赶这一单，路口可以逆行一段，或穿小区抄个近道。",
             "options": [
                {"label": "守规绕路走", "result": "按规矩绕开，慢几分钟，心里踏实。", "delta": {"mood": 1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "rest": 1}},
                {"label": "抄近道赶这单", "result": "省了几分钟，也冒了个风险，餐送到了但人提心吊胆。", "delta": {"mood": -1, "health": -2, "hours": 0, "income": 2, "units": 0}, "axis": {"rush": 1, "alone": 1}},
                {"label": "看人少再走近路", "result": "挑没车的路段才走近路，自己心里有数。", "delta": {"mood": 0, "health": -1, "hours": 0, "income": 1, "units": 0}, "axis": {"alone": 1}}
             ]},
            {"id": "r9", "type": "leisure", "period": "afternoon_low", "time": "15:30",
             "cause": "下午低峰，订单稀疏，这一阵可以自己安排。",
             "options": [
                {"label": "找地方歇会儿", "result": "坐一坐、补补水，身体缓过来一些。", "delta": {"mood": 4, "health": 3, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "接个远单多跑一趟", "result": "多结一单的钱，人也更累。", "delta": {"mood": -1, "health": -3, "hours": 0.6, "income": 0, "units": 1}, "axis": {"run": 1}},
                {"label": "顺路再刷两单", "result": "顺着片区又接了两单，不多不少。", "delta": {"mood": 1, "health": -1, "hours": 0.8, "income": 0, "units": 2}, "axis": {"run": 0.5}}
             ]},
            {"id": "r10", "type": "overtime", "period": "evening_peak", "time": "19:10",
             "cause": "晚高峰过半，站长问要不要延长在线，再跑一段。",
             "options": [
                {"label": "跑完排班就收工", "result": "按计划下线，不勉强自己。", "delta": {"mood": 0, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "再加跑两小时", "result": "多跑晚市尾单，多结几单，身体透支一截。", "delta": {"mood": -2, "health": -5, "hours": 2.0, "income": 0, "units": 4}, "axis": {"run": 1}},
                {"label": "顺路帮同行捎一口袋餐", "result": "顺路替疲惫的同行捎了一袋餐，对方记了人情，自己多跑一截。", "delta": {"mood": 5, "health": -2, "hours": 0.5, "income": 0, "units": 1}, "axis": {"help": 1}}
             ]},
            {"id": "r11", "type": "rest", "period": "noon", "time": "13:10",
             "cause": "午间难得缓口气，路边能靠的地方不多，这一阵你打算怎么歇？",
             "options": [
                {"label": "找路边长椅靠十分钟", "result": "坐着补了补水，腿和腰缓过来一截。", "delta": {"mood": 2, "health": 2, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "趴电动车上眯一会儿", "result": "在车上打了个盹，精神回了点，腿还是发酸。", "delta": {"mood": 1, "health": 1, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1, "alone": 1}},
                {"label": "不歇，接着跑单", "result": "不敢停，继续接下一单，身体又紧了一截。", "delta": {"mood": -1, "health": -2, "hours": 0, "income": 0, "units": 1}, "axis": {"run": 1, "alone": 1}}
             ]},
            {"id": "r12", "type": "leisure", "period": "night", "time": "21:30",
             "cause": "收工回到住处，天已经黑透，这一晚你打算怎么安排？",
             "options": [
                {"label": "冲个热水澡早点躺下", "result": "洗去一天的疲惫，腰和腿松下来，睡个安稳觉。", "delta": {"mood": 2, "health": 2, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "刷会儿手机再睡", "result": "躺着刷了一会儿短视频，精神头散了些，睡得晚了一点。", "delta": {"mood": 1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"alone": 1}},
                {"label": "琢磨明天跑哪片", "result": "盘算明天哪个片区单多，心里有了数，躺得稍晚。", "delta": {"mood": -1, "health": -1, "hours": 0, "income": 0, "units": 0}, "axis": {"run": 1}}
             ]}
        ]
    },

    # ==================== 2. 网约车司机（抽成/租金，先扣成本） ====================
    {
        "id": "rideshare_driver",
        "name": "网约车司机",
        "cat": "4-02",
        "pay": {"model": "commission", "unitName": "趟", "gross": 420, "commissionRate": 0.22,
                "rental": 130, "energy": 70, "baseHours": 9.5, "baseUnits": 28, "baseIncome": 128},
        "persona": [
            {"role": "网约车司机 · 男 · 38 岁 · 成都", "sub": "本地农村 · 已婚 · 两个孩子 · 与家人同住 · 初中",
             "tags": [["stat", "统计：性别/年龄/区域/城乡/行业"], ["prob", "概率：婚姻/子女"], ["scene", "情景：路况/乘客/事件"]]},
            {"role": "网约车司机 · 男 · 45 岁 · 郑州", "sub": "外来迁入 · 已婚 · 合租 · 高中",
             "tags": [["stat", "统计：性别/年龄/区域/城乡/行业"], ["prob", "概率：婚姻/迁移"], ["scene", "情景：路况/乘客/事件"]]}
        ],
        "baseline": {
            "health": 64, "mood": 60, "hours": 9.5, "income": 128, "units": 28, "deliver": "好评率约 92%",
            "subHealth": "久坐腰酸，下肢发胀", "subMood": "平淡，偶有顺畅",
            "incomeSub": "无底薪 · 流水抽成后 − 租金/能耗", "hoursSub": "在线等单时长计入", "deliverSub": "好评率约 92%",
            "ordersJ": "趟数中位", "hoursJ": "高于通勤族", "incomeJ": "扣成本后区间内", "deliverJ": "交付平稳",
            "conclude": "在线近 10 小时，扣掉租金抽成和能耗后净收入处于区间内；久坐与等待是主要消耗，当天没有明显波折。",
            "eval": "车停着也要算成本，人坐着等单；流水好看不落到口袋里，租金和能耗先扣走，休息一天就没有进项。"
        },
        "profile": {
            "workForm": "独立驾驶", "coopDensity": "低", "coopForm": "无同岗协作", "lunch": "车里放倒的座椅上",
            "pressure": "空驶等待与成本", "social": "乘客、独自一人", "bodyLoad": "久坐驾驶"
        },
        "voices": {
            "help": {"name": "独自上路的人", "sentence": "这一天大多自己握方向盘，难处也自己扛着。", "soul": "满车乘客到了各自的地方，谁记得你这一路？", "line": "这一天你大多自己握方向盘，{units} 趟里有一程是替旁人顺手带的；车厢里的照应，下车就散了。"},
            "talk": {"name": "会先解释的人", "sentence": "路线和费用有疑问，你先把导航和情况说清，不硬顶。", "soul": "你守的是这趟车程的平稳，还是心里那点不被误解的委屈？", "line": "路线和费用有疑问，你先把导航说清，{units} 趟的平稳是沟通稳住的，没有硬顶回去。"},
            "run": {"name": "往前赶的方向盘", "sentence": "你围着流水和趟数跑，堵车空驶都自己消化。", "soul": "多跑的这一段，是省下的成本，还是熬掉的身体？", "line": "今天在线 {hours} 小时、跑了 {units} 趟，流水围着趟数转，腰背也跟着坐了一天。"},
            "rest": {"name": "停得下来的人", "sentence": "低峰你肯在阴凉处歇口气，没让车轮一直转。", "soul": "这一阵熄火休息，是留给自己的，还是充电都得算着里程？", "line": "低峰里你肯在阴凉处歇口气，{units} 趟没有硬拉满，人还缓得过来。"},
            "neutral": {"name": "独自跑完一天的司机", "sentence": "把今天的趟数跑完，空驶和等待都自己担着。", "soul": "这一程一程的路，最后留下的是流水，还是一身腰酸？", "line": "把今天 {units} 趟跑完，空驶和等待都自己担着，和路上多数司机的一天差不多。"}
        },
        "events": {
            "pool": {
                "action": ["收拾车内卫生", "活动脖子手腕", "核对导航路线", "拍了拍脚垫", "检查胎压车况", "整理数据线"],
                "place": ["车站门口", "充电站", "写字楼楼下", "商圈路边", "停车场", "酒店门口"],
                "env": ["早高峰车多", "天气闷热", "风不大", "天色擦黑", "路面刚干", "出着太阳"],
                "body": ["腰有点酸", "精神尚可", "下肢发胀", "手腕发僵", "脑子还清醒"],
                "pos": ["乘客主动帮行李腾位置", "一路绿灯行程顺畅", "乘客给了好评", "长途单高速跑得顺畅", "顺路两单方向一致", "停在阴凉处歇了口气"],
                "neg": ["被加塞别了一下", "空驶排队等长途", "乘客投诉绕路", "堵车油耗电耗上去", "久坐腰酸发胀", "乘客语气不好"]
            },
            "slots": {
                "wake": [
                    {"tpl": "闹钟起得比上班早，摸黑洗漱，先检查车辆。", "polarity": "neutral"},
                    {"tpl": "昨晚睡够，上车先活动了下脖子手腕。", "polarity": "pos"},
                    {"tpl": "出车前绕车看了一圈，{action}。", "polarity": "neutral"},
                    {"tpl": "爱人留了早饭，匆匆扒了两口。", "polarity": "neutral"},
                    {"tpl": "天没亮就出门，{body}，在座位上缓了缓。", "polarity": "neg", "delta": {"health": -1}},
                    {"tpl": "手机充好电，{action}。", "polarity": "neutral"}
                ],
                "morning_peak": [
                    {"tpl": "早高峰车站排队打车的人排到路边，按顺序接了第一单。", "polarity": "neutral"},
                    {"tpl": "充电/加油排队，趁空档啃了两口早饭。", "polarity": "neutral"},
                    {"tpl": "导航播报一段拥堵，提前绕开主路。", "polarity": "pos"},
                    {"tpl": "{place}，你{action}。", "polarity": "neutral"},
                    {"tpl": "早高峰连续几个短途，来回挪车。", "polarity": "neg"},
                    {"tpl": "一位乘客赶时间，上车就说快走。", "polarity": "neutral"}
                ],
                "forenoon": [
                    {"tpl": "乘客上车说赶时间，你选了最快的路线。", "polarity": "neutral"},
                    {"tpl": "等红灯时看了眼今天的流水和里程。", "polarity": "neutral"},
                    {"tpl": "{pos}。", "polarity": "pos"},
                    {"tpl": "{place}等单，刷了眼消息群。", "polarity": "neutral"},
                    {"tpl": "路上被加塞别了一下，憋了口气。", "polarity": "neg"},
                    {"tpl": "顺路捎上两位方向一致的乘客。", "polarity": "neutral"}
                ],
                "noon": [
                    {"tpl": "中午在充电站吃饭，旁边也是跑车的师傅。", "polarity": "neutral"},
                    {"tpl": "接了个机场长途单，高速上跑得顺畅。", "polarity": "pos"},
                    {"tpl": "乘客下车时叮嘱了句慢点开车。", "polarity": "neutral"},
                    {"tpl": "一段路绕了点，里程和流水都上来些。", "polarity": "neutral"},
                    {"tpl": "等单时{env}，车里有点闷。", "polarity": "neg"},
                    {"tpl": "和充电站师傅聊了聊今天的单价。", "polarity": "neutral"}
                ],
                "afternoon_low": [
                    {"tpl": "下午单量回落，在阴凉处停着眯了二十分钟。", "polarity": "neutral"},
                    {"tpl": "买了瓶水，和门卫聊了两句天气。", "polarity": "neutral"},
                    {"tpl": "查了下电池/油量，盘算今天够不够收工。", "polarity": "neutral"},
                    {"tpl": "翻了眼家里发来的孩子作业照片。", "polarity": "pos"},
                    {"tpl": "车内通风，把车窗降下一条缝。", "polarity": "neutral"},
                    {"tpl": "低峰空驶转了两圈，流水走得慢。", "polarity": "neg"}
                ],
                "evening_peak": [
                    {"tpl": "晚高峰车流密集，一路停停走走。", "polarity": "neutral"},
                    {"tpl": "晚市订单连着几个，方向都顺路。", "polarity": "pos"},
                    {"tpl": "天色暗下来，开了车内小灯。", "polarity": "neutral"},
                    {"tpl": "一位乘客下车道谢，说今天车程稳。", "polarity": "neutral"},
                    {"tpl": "堵车堵了一段，油耗/电耗往上走。", "polarity": "neg"},
                    {"tpl": "平台派了个长途，往城郊方向去。", "polarity": "neutral"}
                ],
                "evening": [
                    {"tpl": "街边亮起灯，路灯一格格往后退。", "polarity": "neutral"},
                    {"tpl": "接到一单方向偏远，回来可能空驶。", "polarity": "neg"},
                    {"tpl": "车内放着电台，声音调得很轻。", "polarity": "neutral"},
                    {"tpl": "看了眼流水，扣完成本还剩多少。", "polarity": "neutral"},
                    {"tpl": "碰见认识的师傅，互相点了个头。", "polarity": "neutral"},
                    {"tpl": "腰坐得发酸，下车伸了个懒腰。", "polarity": "neutral"}
                ],
                "night": [
                    {"tpl": "夜班车少，路面空，开得稳一些。", "polarity": "neutral"},
                    {"tpl": "收工前最后一单，乘客态度和气。", "polarity": "pos"},
                    {"tpl": "把车停好，检查车况锁好门。", "polarity": "neutral"},
                    {"tpl": "久坐一天，腰和膝盖发僵。", "polarity": "neg", "delta": {"health": -2}},
                    {"tpl": "给家里发消息，说这就回。", "polarity": "neutral", "ctx": "life"}
                ],
                "bedtime": [
                    {"tpl": "到家家人留了灯，热水备着。", "polarity": "pos"},
                    {"tpl": "算了算今天扣完成本剩多少。", "polarity": "neutral"},
                    {"tpl": "揉了揉腰和膝盖，久坐发僵。", "polarity": "neutral"},
                    {"tpl": "躺到床上，车轮声好像还在耳边。", "polarity": "neutral"},
                    {"tpl": "把明天要补的电/油记在手机里。", "polarity": "neutral"},
                    {"tpl": "洗漱完躺下，今天跑了多少趟过了遍脑子。", "polarity": "neutral"}
                ],
                "off": [
                    {"stage": "commute", "t": "把车停回车位，熄火，车厢里安静下来。"},
                    {"stage": "commute", "t": "找了家小馆子吃口热饭，解解乏。"},
                    {"stage": "home", "t": "回家冲了澡，往沙发上一靠，腰背松下来。"},
                    {"stage": "home", "t": "记了记今天流水和成本，心里有数。"},
                    {"stage": "home", "t": "给家人回了消息，蜷在座椅上歇口气。"},
                    {"stage": "bed", "t": "洗漱完躺下，握方向盘的疲劳慢慢散掉。"}
                ]
            }
        },
        "mod": [
            {"tpl": "一路绿灯，行程顺畅，心情放松。", "polarity": "pos", "cause": False, "mood": 4, "health": 1, "level": "scene"},
            {"tpl": "乘客给了好评，心里暖了一下。", "polarity": "pos", "cause": False, "mood": 5, "health": 0, "level": "scene"},
            {"tpl": "长途单顺畅跑完，流水好看。", "polarity": "pos", "cause": False, "mood": 3, "health": 1, "level": "scene"},
            {"tpl": "顺路拼上两单，空驶少了。", "polarity": "pos", "cause": False, "mood": 2, "health": 0, "level": "scene"},
            {"tpl": "停在阴凉处歇了口气，缓过来。", "polarity": "pos", "cause": False, "mood": 2, "health": 2, "level": "scene"},
            {"tpl": "被加塞别了一下，憋了口气。", "polarity": "neg", "cause": True, "mood": -4, "health": 0, "level": "scene"},
            {"tpl": "空驶排队等长途，油电白烧。", "polarity": "neg", "cause": True, "mood": -3, "health": -1, "level": "scene"},
            {"tpl": "乘客投诉绕路，解释半天。", "polarity": "neg", "cause": True, "mood": -5, "health": -1, "level": "scene"},
            {"tpl": "久坐腰酸，下肢发胀。", "polarity": "neg", "cause": True, "mood": 0, "health": -3, "level": "scene"},
            {"tpl": "堵车油耗电耗上去，成本超标。", "polarity": "neg", "cause": True, "mood": 0, "health": 0, "income": -5, "level": "scene"},
            {"tpl": "等红灯时看了眼流水里程。", "polarity": "neutral", "cause": False, "mood": 0, "health": 0, "level": "scene"},
            {"tpl": "整理了车内的纸巾和垃圾袋。", "polarity": "neutral", "cause": False, "mood": 0, "health": 0, "level": "scene"},
            {"tpl": "记了一笔今日趟数和时长。", "polarity": "neutral", "cause": False, "mood": 0, "health": 0, "level": "scene"},
            {"tpl": "和充电站师傅交换了片区域的单况。", "polarity": "neutral", "cause": False, "mood": 0, "health": 0, "level": "scene"},
            {"tpl": "乘客投诉绕路，平台判了小额扣款。", "polarity": "neg", "cause": True, "mood": -3, "health": 0, "income": -6, "level": "scene"},
            {"tpl": "临时小违章被提醒，罚了一笔。", "polarity": "neg", "cause": True, "mood": -2, "health": 0, "income": -8, "level": "scene"},
            {"tpl": "座椅放倒眯了二十分钟，精神回过来一截。", "polarity": "pos", "cause": False, "mood": 2, "health": 2, "level": "scene"}
        ],
        "decisions": [
            {"id": "d1", "type": "task_conflict", "period": "morning_peak", "time": "08:20",
             "cause": "早高峰排队，机场长途单和市区几单同时出现。",
             "options": [
                {"label": "接市区顺路单", "result": "市区周转快，减少空驶，趟数稳一些。", "delta": {"mood": -3, "health": -2, "hours": 0, "income": -5, "units": 0}, "axis": {"rush": 1, "alone": 1}},
                {"label": "空跑排队等机场单", "result": "空驶排队等长途，等待拉长，未必划算。", "delta": {"mood": -6, "health": -3, "hours": 0.8, "income": -20, "units": 0}, "axis": {"alone": 1}},
                {"label": "先接市区再问去向", "result": "上车沟通，顺路再往机场方向带。", "delta": {"mood": -2, "health": -1, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "help": 1}}
             ]},
            {"id": "d2", "type": "customer", "period": "noon", "time": "12:40",
             "cause": "乘客嫌路线绕，觉得你多收费，在车上争执起来。",
             "options": [
                {"label": "解释路线和导航", "result": "把绕行原因和导航记录说清，乘客缓和下来。", "delta": {"mood": 2, "health": -1, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "help": 1}},
                {"label": "不争执听着", "result": "默默听完，把情绪压下，继续开到目的地。", "delta": {"mood": -4, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"alone": 1}},
                {"label": "报备平台核实", "result": "提交导航记录，由后台介入核实费用。", "delta": {"mood": -2, "health": 0, "hours": 0, "income": -2, "units": 0}, "axis": {"talk": 1}}
             ]},
            {"id": "d3", "type": "solo", "period": "afternoon_low", "time": "15:00",
             "cause": "低峰空等，车里只剩你一个，流水走得慢，也没人商量接下来去哪片。",
             "options": [
                {"label": "自己挪到客流多的片区", "result": "主动转场去商圈、写字楼附近等单，多绕一段路。", "delta": {"mood": -1, "health": -2, "hours": 0.5, "income": 0, "units": 1}, "axis": {"run": 1, "alone": 1}},
                {"label": "就守在车里安静等着", "result": "守着原位置不挪窝，眯一会儿，听天由命派单。", "delta": {"mood": 1, "health": 1, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1, "alone": 1}},
                {"label": "自己盘算路况和派单规律", "result": "翻附近路况和以往单量，琢磨哪片更容易出长途，自己拿主意。", "delta": {"mood": 0, "health": 0, "hours": 0.2, "income": 0, "units": 0}, "axis": {"alone": 1, "talk": 0.5}}
             ]},
            {"id": "d4", "type": "fault", "period": "evening_peak", "time": "18:30",
             "cause": "车机/导航故障，或胎压报警，不敢继续跑长途。",
             "options": [
                {"label": "就近检修补胎", "result": "停下来处理车况，耽误了几趟的时间。", "delta": {"mood": -2, "health": -2, "hours": 0.5, "income": -8, "units": 0}, "axis": {"rush": 1}},
                {"label": "自己用随车工具先查", "result": "靠随车工具和说明书先排查，能处理的自己处理。", "delta": {"mood": -2, "health": -2, "hours": 0.3, "income": -5, "units": 0}, "axis": {"alone": 1}},
                {"label": "先跑完手头乘客", "result": "把这位乘客送到，再回来处理车况。", "delta": {"mood": -3, "health": -4, "hours": 0, "income": -3, "units": 0}, "axis": {"alone": 1, "run": 1}}
             ]},
            {"id": "d5", "type": "health", "period": "forenoon", "time": "10:40",
             "cause": "久坐腰酸、眼睛发涩，还撑得住，但状态往下掉。",
             "options": [
                {"label": "咬牙继续跑", "result": "带病上线，硬撑着接单，身体又往下掉一截。", "delta": {"mood": -2, "health": -6, "hours": 0, "income": 0, "units": 1}, "axis": {"alone": 1, "run": 1}},
                {"label": "停车歇会儿活动", "result": "下车走走，缓一阵再接单。", "delta": {"mood": 1, "health": 2, "hours": 0, "income": 0, "units": -1}, "axis": {"rest": 1}},
                {"label": "和调度报备减趟", "result": "说明身体情况，排近一点的单。", "delta": {"mood": 0, "health": 1, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "help": 1}}
             ]},
            {"id": "d6", "type": "family", "period": "morning_peak", "time": "08:50",
             "cause": "家里来电，孩子/老人有点事，需要你回去一趟。",
             "options": [
                {"label": "先跑完早高峰", "result": "挂了电话继续跑，心里一直惦记着家里。", "delta": {"mood": -3, "health": -1, "hours": 0, "income": 0, "units": 0}, "axis": {"alone": 1, "run": 1}},
                {"label": "请家人先照看", "result": "电话里交代清楚，请家人先顶着，晚点再联系。", "delta": {"mood": -1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "help": 1}},
                {"label": "下线回去处理", "result": "当天提前收工回家，少跑一段，收入也少一截。", "delta": {"mood": 1, "health": 0, "hours": -2, "income": -25, "units": -3}, "axis": {"rest": 1, "help": 1}}
             ]},
            {"id": "d7", "type": "pressure", "period": "evening_peak", "time": "19:00",
             "cause": "平台/车队催今晚拉长在线时长，冲流水排名。",
             "options": [
                {"label": "跟着冲一波", "result": "多跑晚市尾单冲排名，身体透支一截。", "delta": {"mood": -2, "health": -5, "hours": 2.0, "income": 0, "units": 3}, "axis": {"run": 1, "rush": 1}},
                {"label": "按自己节奏来", "result": "不被排名推着走，跑到自己的量就收。", "delta": {"mood": 0, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "沟通说明状态", "result": "把今天的情况说清，不硬扛着冲。", "delta": {"mood": 1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1}}
             ]},
            {"id": "d8", "type": "rule", "period": "noon", "time": "12:30",
             "cause": "为省时间，有个红灯可以抢，或绕一段禁行路。",
             "options": [
                {"label": "守规等灯绕路", "result": "按规矩等灯、绕开禁行，慢几分钟，心里踏实。", "delta": {"mood": 1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "rest": 1}},
                {"label": "抢这几秒", "result": "抢了灯省时间，也冒了险，人提心吊胆。", "delta": {"mood": -1, "health": -2, "hours": 0, "income": 2, "units": 0}, "axis": {"rush": 1, "alone": 1}},
                {"label": "看人少再走近路", "result": "挑没车的路段才走近路，自己心里有数。", "delta": {"mood": 0, "health": -1, "hours": 0, "income": 1, "units": 0}, "axis": {"alone": 1}}
             ]},
            {"id": "d9", "type": "leisure", "period": "afternoon_low", "time": "14:30",
             "cause": "下午低峰，这一阵怎么安排？",
             "options": [
                {"label": "停着歇一会儿", "result": "下车活动活动，缓过劲再跑。", "delta": {"mood": 4, "health": 3, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "多拉几个短途", "result": "多跑几趟，人也更累，流水多一点。", "delta": {"mood": -1, "health": -3, "hours": 0.7, "income": 0, "units": 1}, "axis": {"run": 1}},
                {"label": "就近等一单", "result": "守在商圈附近，等顺路订单。", "delta": {"mood": 1, "health": -1, "hours": 0.5, "income": 0, "units": 1}, "axis": {"run": 0.5}}
             ]},
            {"id": "d10", "type": "overtime", "period": "evening_peak", "time": "19:30",
             "cause": "晚高峰过半，要不要再延长在线？",
             "options": [
                {"label": "跑完就收工", "result": "按计划下线，不再硬撑。", "delta": {"mood": 0, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "再跑两小时", "result": "多赶晚市尾单，成本照扣，身体透支。", "delta": {"mood": -2, "health": -5, "hours": 2.0, "income": 0, "units": 3}, "axis": {"run": 1}},
                {"label": "独自在车里眯一会儿", "result": "不接夜单，把座椅放倒歇一阵，自己缓一缓再收工。", "delta": {"mood": 3, "health": 1, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1, "alone": 1}}
             ]},
            {"id": "d11", "type": "rest", "period": "afternoon_low", "time": "14:50",
             "cause": "低峰车里就你一个人，座椅能放倒，这段空档要不要歇？",
             "options": [
                {"label": "放倒座椅眯二十分钟", "result": "在车里打了个盹，精神回过来一截，腰也松了松。", "delta": {"mood": 2, "health": 2, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1, "alone": 1}},
                {"label": "去充电站休息区坐会儿", "result": "下车走动接杯水，和师傅们歇了口气。", "delta": {"mood": 1, "health": 1, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "不歇，继续等单", "result": "守着方向盘不敢熄火，眼睛又发涩一截。", "delta": {"mood": -1, "health": -2, "hours": 0, "income": 0, "units": 0}, "axis": {"run": 1, "alone": 1}}
             ]},
            {"id": "d12", "type": "leisure", "period": "night", "time": "21:30",
             "cause": "收车回到家，里程表停在今天的数，这一晚怎么过？",
             "options": [
                {"label": "早点洗漱歇下", "result": "把车停好，回家洗漱躺下，腰背缓过来一截。", "delta": {"mood": 2, "health": 2, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "顺路吃口夜宵", "result": "顺道买了份夜宵，吃完坐着歇了会儿，睡得晚。", "delta": {"mood": 1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"alone": 1}},
                {"label": "盘算明天去哪片", "result": "合计明天早晚高峰往哪片开，心里有个方向。", "delta": {"mood": -1, "health": -1, "hours": 0, "income": 0, "units": 0}, "axis": {"run": 1}}
             ]}
        ]
    },

    # ==================== 3. 餐饮服务员（月薪包吃住 + 提成） ====================
    {
        "id": "restaurant_server",
        "name": "餐饮服务员",
        "cat": "4-03",
        "pay": {"model": "salary", "unitName": "桌", "baseMonthly": 4800, "workDays": 21.75,
                "commission": 200, "baseHours": 9.0, "baseUnits": 12, "baseIncome": 193},
        "persona": [
            {"role": "餐饮服务员 · 女 · 22 岁 · 长沙", "sub": "未婚 · 独居租房 · 高中/中专",
             "tags": [["stat", "统计：性别/年龄/区域/行业/教育"], ["prob", "概率：婚姻/居住"], ["scene", "情景：客流/顾客/事件"]]},
            {"role": "餐饮服务员 · 女 · 31 岁 · 武汉", "sub": "已婚 · 一个学龄子女 · 与家人同住 · 高中",
             "tags": [["stat", "统计：性别/年龄/区域/行业"], ["prob", "概率：婚姻/子女"], ["scene", "情景：客流/顾客/事件"]]}
        ],
        "baseline": {
            "health": 66, "mood": 64, "hours": 9.0, "income": 221, "units": 12, "deliver": "翻台 12 桌",
            "subHealth": "站班一天，腿脚发胀", "subMood": "忙起来充实，闲时略闷",
            "incomeSub": "日底薪约 ¥221 + 翻台提成", "hoursSub": "站班时长含翻台忙峰", "deliverSub": "翻台 12 桌",
            "ordersJ": "翻台中位", "hoursJ": "长于坐班", "incomeJ": "月薪区间内", "deliverJ": "交付平稳",
            "conclude": "站班约 9 小时，翻台处于中位；包吃住抵消一部分开支，当天节奏平稳，体力消耗主要来自久站。",
            "eval": "一天大半时间站在桌边和过道之间，翻台一波接一波；收入靠底薪加提成，忙不忙直接影响当月结余。"
        },
        "profile": {
            "workForm": "站立服务", "coopDensity": "中高", "coopForm": "帮带桌与传菜", "lunch": "后台休息凳上",
            "pressure": "顾客催菜与翻台", "social": "顾客、同事", "bodyLoad": "久站"
        },
        "voices": {
            "help": {"name": "后厨前厅都照应的人", "sentence": "忙起来你帮邻桌传个菜、搭把手，一桌一桌才转得过来。", "soul": "你替同事站的这几桌，哪天忙不过来谁替你？", "line": "忙起来你帮邻桌传菜搭手，{units} 桌里有几桌是替同事撑的；前厅的人情，散场就淡了。"},
            "talk": {"name": "先稳住顾客的人", "sentence": "客人催菜有情绪，你先上前说明进度，把火气缓下来。", "soul": "这一桌的体面，是你赔出来的耐心，还是岗位本该有的样子？", "line": "客人催菜有情绪，你先上前说明进度，{units} 桌的火气是你耐心缓下来的。"},
            "run": {"name": "脚不沾地的人", "sentence": "翻台一波接一波，你跟着节奏在过道里来回跑。", "soul": "站到脚胀的这一天，换回来的是提成，还是没被看见的疲惫？", "line": "今天站了 {hours} 小时、照应了 {units} 桌，翻台一波接一波，腿脚也跟着跑了一天。"},
            "rest": {"name": "站得住也歇得住的人", "sentence": "歇市你肯坐下缓一缓，没把久站当成铁打的。", "soul": "这片刻坐下，是偷个懒，还是腿在求你别再撑？", "line": "歇市里你肯坐下缓一缓，{units} 桌没有硬撑满，腿还收得住。"},
            "neutral": {"name": "稳稳站完一天的服务员", "sentence": "一桌一桌照应完今天的客人，不疾不徐。", "soul": "你记下的口味和招呼，散场后还有谁记得？", "line": "一桌一桌照应完今天 {units} 桌，不疾不徐，和店里多数服务员的一天差不多。"}
        },
        "events": {
            "pool": {
                "action": ["擦桌摆椅", "补齐醋壶纸巾", "核对预订桌数", "整理备货间", "端托盘传菜", "核对账单"],
                "place": ["大厅过道", "包厢门口", "出餐口", "收银台", "备货间", "后厨门口"],
                "env": ["午市人多", "店里闷热", "风不大", "天色擦黑", "出着太阳", "地面刚拖过"],
                "body": ["腿有点胀", "精神尚可", "嗓子发干", "手腕发酸", "脑子还清醒"],
                "pos": ["顾客称赞菜量足", "老顾客进门打招呼", "一桌结账核对顺利", "翻台顺畅客人客气", "收到一句好评", "领班肯定了安排"],
                "neg": ["两桌同时催菜", "被顾客催得急", "托盘端得手臂酸", "客人抱怨上菜慢", "账单差点算混", "站久了腿脚胀"]
            },
            "slots": {
                "wake": [
                    {"tpl": "到店前先换好工服，拢好头发。", "polarity": "neutral"},
                    {"tpl": "赶早班，路上啃了个包子，没顾上喝口热的。", "polarity": "neutral"},
                    {"tpl": "看了眼今天排班，午市晚市都满。", "polarity": "neutral"},
                    {"tpl": "早班路上买了个包子揣着。", "polarity": "neutral"},
                    {"tpl": "没睡够，{body}，在门口缓了缓。", "polarity": "neg", "delta": {"health": -1}},
                    {"tpl": "工服熨平，工牌别好。", "polarity": "neutral"}
                ],
                "morning_peak": [
                    {"tpl": "开店前擦好桌子、摆好碗筷，备好茶水。", "polarity": "neutral"},
                    {"tpl": "后厨备料声响起，先把大厅通风。", "polarity": "neutral"},
                    {"tpl": "提前到岗，把交接班的酒水点对一遍。", "polarity": "neutral"},
                    {"tpl": "早上人少，{action}。", "polarity": "neutral"},
                    {"tpl": "领班交代今天备餐的注意事项。", "polarity": "neutral"},
                    {"tpl": "第一波早客进门，上前迎客引座。", "polarity": "neutral"}
                ],
                "forenoon": [
                    {"tpl": "帮着把桌椅摆整齐，{action}。", "polarity": "neutral"},
                    {"tpl": "先把包厢的茶具和碗筷烫好。", "polarity": "neutral"},
                    {"tpl": "核对今天预订的包厢和桌数。", "polarity": "neutral"},
                    {"tpl": "灶台忙，先帮着传了两趟菜。", "polarity": "neutral"},
                    {"tpl": "一桌抱怨菜上得慢，语气冲，你听着赔不是。", "polarity": "neg"},
                    {"tpl": "台账记了一笔备货余量。", "polarity": "neutral"}
                ],
                "noon": [
                    {"tpl": "午市满座，端着托盘在过道穿梭。", "polarity": "neutral"},
                    {"tpl": "顾客招手加菜，快步记下单子。", "polarity": "neutral"},
                    {"tpl": "客人催上菜催了两遍，你赔着笑去后厨盯。", "polarity": "neg"},
                    {"tpl": "收拾翻台，擦桌摆椅赶紧接着下一桌。", "polarity": "neutral"},
                    {"tpl": "两桌同时喊加水，端着壶来回跑。", "polarity": "neg"},
                    {"tpl": "托盘端久了，肩膀和手腕一阵阵发酸。", "polarity": "neg", "delta": {"health": -1}}
                ],
                "afternoon_low": [
                    {"tpl": "下午歇市，在后厨长条凳上坐会儿。", "polarity": "neutral"},
                    {"tpl": "帮着摘菜、打包调料包。", "polarity": "neutral"},
                    {"tpl": "喝口热水，揉了站酸的小腿。", "polarity": "neutral"},
                    {"tpl": "翻看排班表，看明天忙不忙。", "polarity": "neutral"},
                    {"tpl": "给家里回了条消息。", "polarity": "pos"},
                    {"tpl": "站了一上午，腿脚发胀。", "polarity": "neg", "delta": {"health": -1}}
                ],
                "evening_peak": [
                    {"tpl": "晚市人流涌进来，厅里坐满。", "polarity": "neutral"},
                    {"tpl": "一桌结账，你帮着核对了账单。", "polarity": "neutral"},
                    {"tpl": "{pos}。", "polarity": "pos"},
                    {"tpl": "晚高峰翻台连着几轮，脚步没停。", "polarity": "neutral"},
                    {"tpl": "路过包厢，记下加酒的需求。", "polarity": "neutral"},
                    {"tpl": "托盘端得满，手臂有点抖。", "polarity": "neg"}
                ],
                "evening": [
                    {"tpl": "散客慢慢少下来，收了几张桌子。", "polarity": "neutral"},
                    {"tpl": "帮后厨核对今晚剩菜和库存。", "polarity": "neutral"},
                    {"tpl": "一桌客人临走夸你周到。", "polarity": "pos"},
                    {"tpl": "换了班的同事聊了两句今天的忙闲。", "polarity": "neutral"},
                    {"tpl": "腿酸得找地方靠了靠。", "polarity": "neutral"},
                    {"tpl": "整理明天要备的餐具数量。", "polarity": "neutral"}
                ],
                "night": [
                    {"tpl": "打烊后擦桌扫地，清点餐具。", "polarity": "neutral"},
                    {"tpl": "后厨帮忙收拾剩饭剩菜。", "polarity": "neutral"},
                    {"tpl": "回到宿舍/家，烫了烫脚。", "polarity": "pos", "ctx": "life"},
                    {"tpl": "算了算这个月提成能拿多少。", "polarity": "neutral"},
                    {"tpl": "站到最后，腰背松下来却发僵。", "polarity": "neg", "delta": {"health": -1}},
                    {"tpl": "卸了工服，挂好工牌。", "polarity": "neutral", "ctx": "life"}
                ],
                "bedtime": [
                    {"tpl": "躺下前给家里报了声平安。", "polarity": "pos"},
                    {"tpl": "揉了揉小腿和脚踝，一天站班。", "polarity": "neutral"},
                    {"tpl": "看了眼明天上班时间，定好闹钟。", "polarity": "neutral"},
                    {"tpl": "刷会儿手机，店里今天的事过一遍。", "polarity": "neutral"},
                    {"tpl": "泡了脚，热水裹到腿上。", "polarity": "neutral"},
                    {"tpl": "熄灯前把工服收拾好。", "polarity": "neutral"}
                ],
                "off": [
                    {"stage": "commute", "t": "换下工装，把头发散下来，肩膀松了。"},
                    {"stage": "commute", "t": "员工食堂吃了口热的，站一天的脚缓一缓。"},
                    {"stage": "commute", "t": "走在回家路上，不用再惦记哪桌催菜。"},
                    {"stage": "home", "t": "到家洗漱完，泡了泡脚，腿上酸胀散一点。"},
                    {"stage": "home", "t": "瘫在床上翻了翻手机，嗓子终于能歇着。"},
                    {"stage": "bed", "t": "定好闹钟，把明天要穿的工服备好。"}
                ]
            }
        },
        "mod": [
            {"tpl": "翻台顺畅，客人客气，心情不错。", "polarity": "pos", "cause": False, "mood": 4, "health": 1, "level": "scene"},
            {"tpl": "收到小费/好评，踏实一截。", "polarity": "pos", "cause": False, "mood": 5, "health": 0, "level": "scene"},
            {"tpl": "老顾客常来，跟你熟络。", "polarity": "pos", "cause": False, "mood": 3, "health": 0, "level": "scene"},
            {"tpl": "歇市坐下来，腿缓过来。", "polarity": "pos", "cause": False, "mood": 2, "health": 2, "level": "scene"},
            {"tpl": "帮后厨搭手，师傅夸你麻利。", "polarity": "pos", "cause": False, "mood": 2, "health": 0, "level": "scene"},
            {"tpl": "被顾客催得急，心里发紧。", "polarity": "neg", "cause": True, "mood": -4, "health": 0, "level": "scene"},
            {"tpl": "站班久了，腿脚发胀发酸。", "polarity": "neg", "cause": True, "mood": 0, "health": -3, "level": "scene"},
            {"tpl": "客人抱怨上菜慢，语气冲。", "polarity": "neg", "cause": True, "mood": -5, "health": -1, "level": "scene"},
            {"tpl": "托盘端久了，手臂肩膀酸。", "polarity": "neg", "cause": True, "mood": 0, "health": -2, "level": "scene"},
            {"tpl": "错把账单算混，差点出岔子。", "polarity": "neg", "cause": True, "mood": -3, "health": -1, "level": "scene"},
            {"tpl": "整理了纸巾筷套和醋壶。", "polarity": "neutral", "cause": False, "mood": 0, "health": 0, "level": "scene"},
            {"tpl": "记了一笔今日翻台桌数。", "polarity": "neutral", "cause": False, "mood": 0, "health": 0, "level": "scene"},
            {"tpl": "核对了预订和包厢。", "polarity": "neutral", "cause": False, "mood": 0, "health": 0, "level": "scene"},
            {"tpl": "和同事对了交接班的酒水点。", "polarity": "neutral", "cause": False, "mood": 0, "health": 0, "level": "scene"},
            {"tpl": "账单算混差点多算，客人退回核对。", "polarity": "neg", "cause": True, "mood": -2, "health": 0, "income": -3, "level": "scene"},
            {"tpl": "一桌投诉上菜慢，领班记了一笔。", "polarity": "neg", "cause": True, "mood": -3, "health": 0, "income": -4, "level": "scene"},
            {"tpl": "长条凳坐了一刻钟，腿脚松下来一截。", "polarity": "pos", "cause": False, "mood": 2, "health": 2, "level": "scene"}
        ],
        "decisions": [
            {"id": "s1", "type": "task_conflict", "period": "noon", "time": "12:20",
             "cause": "午市满座，两桌同时催菜，出餐跟不上。",
             "options": [
                {"label": "先安抚近桌", "result": "近桌先稳住，远桌稍等，翻台节奏勉强压住。", "delta": {"mood": -7, "health": -3, "hours": 0, "income": -5, "units": 0}, "axis": {"rush": 1, "alone": 1}},
                {"label": "两桌一起等", "result": "两桌都催，翻台拖慢，收到抱怨。", "delta": {"mood": -12, "health": -5, "hours": 0, "income": -15, "units": 0}, "axis": {"alone": 1}},
                {"label": "逐桌说明进度", "result": "逐桌沟通，客人理解，两桌都稳住。", "delta": {"mood": -3, "health": -1, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "help": 1}}
             ]},
            {"id": "s2", "type": "customer", "period": "noon", "time": "12:35",
             "cause": "一位顾客对菜品/账单不满，在桌边提高了声音。",
             "options": [
                {"label": "上前倾听解释", "result": "把情况说清，换菜或核对账单，客人缓和下来。", "delta": {"mood": 2, "health": -1, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "help": 1}},
                {"label": "请领班来处理", "result": "通知领班接手，自己先顾其他桌。", "delta": {"mood": -1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1}},
                {"label": "按规矩回应不争辩", "result": "默默听完，把情绪压下，继续照应其他桌。", "delta": {"mood": -4, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"alone": 1}}
             ]},
            {"id": "s3", "type": "coop", "period": "afternoon_low", "time": "15:00",
             "cause": "同事忙不过来，喊你帮带两桌或帮后厨传菜。",
             "options": [
                {"label": "帮带两桌", "result": "替他分担了两桌，对方记下人情，自己多站一阵。", "delta": {"mood": 5, "health": -2, "hours": 0.5, "income": 0, "units": 1}, "axis": {"help": 1}},
                {"label": "先顾自己片区", "result": "手上桌还没收完，先保住自己这片。", "delta": {"mood": -1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"alone": 1}},
                {"label": "挑近桌搭手", "result": "挑最近一桌搭把手，其余让他自己安排。", "delta": {"mood": 2, "health": -1, "hours": 0.3, "income": 0, "units": 1}, "axis": {"run": 0.5, "help": 1}}
             ]},
            {"id": "s4", "type": "fault", "period": "evening_peak", "time": "19:20",
             "cause": "餐具不够/传菜电梯卡住，出餐周转不过来。",
             "options": [
                {"label": "找备用餐具催后厨", "result": "想办法周转，耽误了几桌的时间。", "delta": {"mood": -2, "health": -2, "hours": 0.5, "income": -5, "units": 0}, "axis": {"rush": 1}},
                {"label": "请领班协调", "result": "上报调度餐具和人手，等人安排。", "delta": {"mood": -2, "health": -2, "hours": 0.3, "income": -3, "units": 0}, "axis": {"talk": 1, "help": 1}},
                {"label": "先收拾手头桌", "result": "把能收的桌先收完，再处理卡住的。", "delta": {"mood": -3, "health": -4, "hours": 0, "income": -3, "units": 0}, "axis": {"alone": 1, "run": 1}}
             ]},
            {"id": "s5", "type": "health", "period": "forenoon", "time": "10:20",
             "cause": "一早嗓子哑/脚疼，还撑得住，但状态往下掉。",
             "options": [
                {"label": "咬牙继续站", "result": "带病站班，硬撑着迎客，身体又往下掉一截。", "delta": {"mood": -2, "health": -6, "hours": 0, "income": 0, "units": 1}, "axis": {"alone": 1, "run": 1}},
                {"label": "靠墙歇会儿喝水", "result": "缓一阵再迎客，少照应几桌。", "delta": {"mood": 1, "health": 2, "hours": 0, "income": 0, "units": -1}, "axis": {"rest": 1}},
                {"label": "和领班报备减台", "result": "说明情况，排轻一点的片区。", "delta": {"mood": 0, "health": 1, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "help": 1}}
             ]},
            {"id": "s6", "type": "family", "period": "morning_peak", "time": "09:00",
             "cause": "家里来电，孩子/老人有点事，需要你回去一趟。",
             "options": [
                {"label": "先上完午市再回", "result": "挂了电话继续忙，心里一直惦记着家里。", "delta": {"mood": -3, "health": -1, "hours": 0, "income": 0, "units": 0}, "axis": {"alone": 1, "run": 1}},
                {"label": "请家人先照看", "result": "电话里交代清楚，请家人先顶着，晚点再联系。", "delta": {"mood": -1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "help": 1}},
                {"label": "请假回去处理", "result": "提前下班回家，少站一段，提成也少一截。", "delta": {"mood": 1, "health": 0, "hours": -2, "income": -18, "units": -2}, "axis": {"rest": 1, "help": 1}}
             ]},
            {"id": "s7", "type": "pressure", "period": "evening_peak", "time": "19:40",
             "cause": "领班催今晚多翻台，包厢还等着加人。",
             "options": [
                {"label": "跟着翻一波", "result": "多守晚市尾台翻台，身体透支一截。", "delta": {"mood": -2, "health": -5, "hours": 2.0, "income": 0, "units": 2}, "axis": {"run": 1, "rush": 1}},
                {"label": "按自己节奏来", "result": "不被催促推着走，照应到自己的量就好。", "delta": {"mood": 0, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "沟通请调人手", "result": "说明忙不过来，请协调人手，不硬扛。", "delta": {"mood": 1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1}}
             ]},
            {"id": "s8", "type": "rule", "period": "noon", "time": "12:25",
             "cause": "为快一点，边角剩菜想凑合用，账单上一壶茶想少算。",
             "options": [
                {"label": "守规按流程", "result": "按规矩出餐结账，慢一点，心里踏实。", "delta": {"mood": 1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "rest": 1}},
                {"label": "图省事凑一下", "result": "省了事，也埋了投诉和食安隐患。", "delta": {"mood": -1, "health": -2, "hours": 0, "income": 2, "units": 0}, "axis": {"rush": 1, "alone": 1}},
                {"label": "不违规前提下从简", "result": "在守规矩的范围内把流程简化。", "delta": {"mood": 0, "health": -1, "hours": 0, "income": 1, "units": 0}, "axis": {"alone": 1}}
             ]},
            {"id": "s9", "type": "leisure", "period": "afternoon_low", "time": "15:30",
             "cause": "下午歇市，这段时间怎么安排？",
             "options": [
                {"label": "坐着歇会儿", "result": "补补水，腿脚缓过来。", "delta": {"mood": 4, "health": 3, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "帮后厨多搭手", "result": "多干点备料活，站得更久。", "delta": {"mood": -1, "health": -2, "hours": 0.6, "income": 0, "units": 1}, "axis": {"run": 1}},
                {"label": "整理备货", "result": "归置桌椅耗材，轻活缓一缓。", "delta": {"mood": 1, "health": 0, "hours": 0.4, "income": 0, "units": 1}, "axis": {"run": 0.5}}
             ]},
            {"id": "s10", "type": "overtime", "period": "evening_peak", "time": "20:00",
             "cause": "晚市过半，要不要留下来加班？",
             "options": [
                {"label": "到点换班", "result": "按排班下班，不勉强。", "delta": {"mood": 0, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "加两小时班", "result": "多守晚市尾台，提成多些，腿更累。", "delta": {"mood": -2, "health": -5, "hours": 2.0, "income": 0, "units": 2}, "axis": {"run": 1}},
                {"label": "替累了的同事盯两桌", "result": "接手同事两桌收尾和翻台，对方记了人情，自己多站一阵。", "delta": {"mood": 5, "health": -2, "hours": 0.5, "income": 0, "units": 1}, "axis": {"help": 1}}
             ]},
            {"id": "s11", "type": "rest", "period": "afternoon_low", "time": "15:10",
             "cause": "歇市这段空档，后厨长条凳空着，你怎么安排？",
             "options": [
                {"label": "长条凳坐一刻钟", "result": "坐下揉了揉小腿，腿脚松下来一截。", "delta": {"mood": 2, "health": 2, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "员工角落靠墙缓一缓", "result": "站着靠了一会儿，喝口水，嗓子润了润。", "delta": {"mood": 1, "health": 1, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "不歇，接着备料", "result": "趁空档多干点备料活，腿又站酸一截。", "delta": {"mood": -1, "health": -2, "hours": 0, "income": 0, "units": 1}, "axis": {"run": 1}}
             ]},
            {"id": "s12", "type": "leisure", "period": "night", "time": "21:30",
             "cause": "下班换完工服，餐厅最后一桌也走了，这一晚怎么安排？",
             "options": [
                {"label": "回宿舍早早休息", "result": "换掉工服，回宿舍洗漱躺下，腿脚上的乏缓过来。", "delta": {"mood": 2, "health": 2, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "和同事门口坐坐聊聊", "result": "跟同事在门口坐了会儿，聊了聊今天的客人，心情松快。", "delta": {"mood": 1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "help": 1}},
                {"label": "惦记明天备料", "result": "想着明天开餐前要备的料，在脑子里过了一遍。", "delta": {"mood": -1, "health": -1, "hours": 0, "income": 0, "units": 0}, "axis": {"run": 1}}
             ]}
        ]
    },

    # ==================== 4. 快递员（底薪 + 计件） ====================
    {
        "id": "courier",
        "name": "快递员",
        "cat": "4-02",
        "pay": {"model": "piece", "unitName": "件", "baseSalary": 2600, "workDays": 21.75, "perUnit": 1.5,
                "baseUnits": 120, "baseHours": 9.0, "baseIncome": 272, "deduct": 0},
        "persona": [
            {"role": "快递员 · 男 · 30 岁 · 义乌", "sub": "外来迁入 · 已婚 · 合租 · 高中",
             "tags": [["stat", "统计：性别/年龄/区域/行业"], ["prob", "概率：婚姻/迁移"], ["scene", "情景：派件/收件/事件"]]},
            {"role": "快递员 · 男 · 40 岁 · 临沂", "sub": "本地农村 · 已婚 · 两个孩子 · 与家人同住 · 初中",
             "tags": [["stat", "统计：性别/年龄/区域/行业"], ["prob", "概率：婚姻/子女"], ["scene", "情景：派件/收件/事件"]]}
        ],
        "baseline": {
            "health": 65, "mood": 62, "hours": 9.0, "income": 300, "units": 120, "deliver": "派件 120 件",
            "subHealth": "上下楼多，肩背发酸", "subMood": "忙而有序，偶有烦躁",
            "incomeSub": "日底薪约 ¥120 + 计件 ¥1.5/件", "hoursSub": "派件时长含上下楼", "deliverSub": "派件 120 件",
            "ordersJ": "件数中位", "hoursJ": "长于坐班", "incomeJ": "计件区间内", "deliverJ": "交付平稳",
            "conclude": "派件约 120 件，在线 9 小时，底薪加计件处于区间内；上下楼和找件是主要体力消耗。",
            "eval": "一车件挨栋挨户送，电话、上楼、找门禁来回跑；收入靠件数堆，旺季淡季差别明显。"
        },
        "profile": {
            "workForm": "流动跑腿", "coopDensity": "中低", "coopForm": "站点顺路帮带", "lunch": "站点角落板凳上",
            "pressure": "派件时效与大件上楼", "social": "客户、站点同事", "bodyLoad": "上下楼负重"
        },
        "voices": {
            "help": {"name": "片区里搭把手的人", "sentence": "顺路帮站点同事带两件、给住户搭个手，片区里彼此照应。", "soul": "你帮着扛上去的这一件，下次大件谁替你搭把手？", "line": "顺路你帮同事带几件、给住户搭个手，{units} 件里有一程是替别人扛的；片区里这点照应，下一趟未必还得还。"},
            "talk": {"name": "先联系客户的人", "sentence": "不在家、拒收、破损，你先电话沟通约时间，不硬塞。", "soul": "这一通电话，是保住了一件，还是少了一次争执？", "line": "不在家、拒收、破损，你先电话沟通约时间，{units} 件是这样一件件稳住的。"},
            "run": {"name": "挨栋跑的人", "sentence": "你围着件数和楼栋跑，上下楼一趟接一趟。", "soul": "多派的这几件，换成了计件，还是磨酸的肩背？", "line": "今天在线 {hours} 小时、派了 {units} 件，上下楼一趟接一趟，肩背也跟着磨了一天。"},
            "rest": {"name": "喘得过来的人", "sentence": "低峰你肯在网点歇口气，没把件数当成不能停的任务。", "soul": "这片刻靠墙，是歇一歇，还是腰腿在喊停？", "line": "低峰你肯在网点歇口气，{units} 件没有当成不能停的任务，腰腿还缓得过来。"},
            "neutral": {"name": "稳稳派完一天的快递员", "sentence": "把片区的件送完，上楼、找柜、签收一件件来。", "soul": "你送上楼的这些包裹，有多少人当面说过一声谢？", "line": "把片区 {units} 件送完，上楼、找柜、签收一件件来，和站点多数快递员的一天差不多。"}
        },
        "events": {
            "pool": {
                "action": ["扫码出库分件", "核对派件清单", "打包退货包裹", "整理货仓货架", "填写面单", "搬包裹上车"],
                "place": ["站点货仓", "小区门口", "快递柜旁", "单元楼道", "驿站门口", "收发室"],
                "env": ["清早凉快", "天气闷热", "风不大", "天色擦黑", "刚下过雨", "出着太阳"],
                "body": ["肩背发酸", "精神尚可", "腿有点沉", "手腕发僵", "脑子还清醒"],
                "pos": ["客户签收道了谢", "客户主动好评", "一趟多件顺路", "住户递来一瓶水", "头几户都有人", "顺路带两件"],
                "neg": ["客户拒收抱怨", "大件爬楼肩背酸", "包裹错分来回跑", "电话联系不上客户", "雨天包裹要防湿", "推车件有点晃"]
            },
            "slots": {
                "wake": [
                    {"tpl": "清早站点开门，先扫码出库分件。", "polarity": "neutral"},
                    {"tpl": "天气凉爽，骑车出门状态不错。", "polarity": "pos"},
                    {"tpl": "检查扫描枪电量，备好塑料袋和笔。", "polarity": "neutral"},
                    {"tpl": "早饭在站点凑合啃了口。", "polarity": "neutral"},
                    {"tpl": "昨晚整理清单到很晚，{body}，起得困。", "polarity": "neg", "delta": {"health": -1}},
                    {"tpl": "把工服扎好，戴上手套。", "polarity": "neutral"}
                ],
                "morning_peak": [
                    {"tpl": "到站点先分件，按楼栋把包裹码上车。", "polarity": "neutral"},
                    {"tpl": "清早小区安静，上楼送件快一些。", "polarity": "neutral"},
                    {"tpl": "头几户都有人，签收顺利。", "polarity": "pos"},
                    {"tpl": "裹好工服，检查扫描枪电量。", "polarity": "neutral"},
                    {"tpl": "包裹有点多，摞了满满一车。", "polarity": "neg"},
                    {"tpl": "出门前喝足水，备上塑料袋。", "polarity": "neutral"}
                ],
                "forenoon": [
                    {"tpl": "老小区没电梯，扛着件爬了六层，喘得厉害。", "polarity": "neg", "delta": {"health": -1}},
                    {"tpl": "客户不在家，按约定放驿站/柜。", "polarity": "neutral"},
                    {"tpl": "大件扛上三楼，腰上一沉。", "polarity": "neutral"},
                    {"tpl": "一个包裹面单磨损，打电话核对。", "polarity": "neutral"},
                    {"tpl": "电话打不通，跑了两趟才敲开门。", "polarity": "neg"},
                    {"tpl": "包裹压皱了一角，客户当面记了一笔。", "polarity": "neg", "delta": {"income": -2}}
                ],
                "noon": [
                    {"tpl": "午间住户陆续回家，收件顺一些。", "polarity": "neutral"},
                    {"tpl": "大件包裹拖过小区花坛。", "polarity": "neutral"},
                    {"tpl": "两栋楼都有大件要上楼，时间紧。", "polarity": "neg"},
                    {"tpl": "电话联系不在家的客户约时间。", "polarity": "neutral"},
                    {"tpl": "一趟带了五个同小区的件，胳膊压得发麻。", "polarity": "neutral"},
                    {"tpl": "擦了把汗，就着随身带的水喝两口。", "polarity": "neutral"}
                ],
                "afternoon_low": [
                    {"tpl": "在网点歇口气，腰直不起来。", "polarity": "neutral"},
                    {"tpl": "揽收了几个退货包裹，打包封好。", "polarity": "neutral"},
                    {"tpl": "揉了揉肩膀，腿肚子发紧。", "polarity": "neg", "delta": {"health": -1}},
                    {"tpl": "翻了眼派件记录，看还差多少。", "polarity": "neutral"},
                    {"tpl": "树荫下等发件客户过来，等了一阵。", "polarity": "neutral"},
                    {"tpl": "同一批件来回扫了几遍，核对无误。", "polarity": "neutral"}
                ],
                "evening_peak": [
                    {"tpl": "下班高峰，住户陆续回家，收件顺一些。", "polarity": "neutral"},
                    {"tpl": "上门送件，客户签收时道了谢。", "polarity": "neutral"},
                    {"tpl": "晚高峰件多，两个小区顺路带。", "polarity": "neutral"},
                    {"tpl": "客户临时改了收货地点，绕过去重新投。", "polarity": "neutral"},
                    {"tpl": "搬着包裹穿过小区花坛。", "polarity": "neutral"},
                    {"tpl": "推车拐过路口，件有点晃。", "polarity": "neg"}
                ],
                "evening": [
                    {"tpl": "一天派件接近尾声，核对剩余件。", "polarity": "neutral"},
                    {"tpl": "揽收的退货打包封好上车。", "polarity": "neutral"},
                    {"tpl": "雨淋了半条街，包裹在怀里护着。", "polarity": "neg", "delta": {"health": -1}},
                    {"tpl": "和站点同事对了今日件数。", "polarity": "neutral"},
                    {"tpl": "肩背酸，换了个肩扛件。", "polarity": "neutral"},
                    {"tpl": "看了眼今日揽收和派件量。", "polarity": "neutral"}
                ],
                "night": [
                    {"tpl": "收工回到网点，交回扫描枪。", "polarity": "neutral"},
                    {"tpl": "到家孩子写作业，爱人留了饭。", "polarity": "pos", "ctx": "life"},
                    {"tpl": "一天上下楼，腿和腰发酸。", "polarity": "neg", "delta": {"health": -2}},
                    {"tpl": "记下今天揽收了多少件。", "polarity": "neutral"},
                    {"tpl": "把工服挂好，泡了脚。", "polarity": "neutral", "ctx": "life"}
                ],
                "bedtime": [
                    {"tpl": "洗漱完躺下，楼道里上下楼的画面还在转。", "polarity": "neutral"},
                    {"tpl": "算了算今天计件能结多少。", "polarity": "neutral"},
                    {"tpl": "给家里回了条消息。", "polarity": "pos"},
                    {"tpl": "把明天要带的打包袋备好。", "polarity": "neutral"},
                    {"tpl": "揉了揉腿和腰，缓一缓。", "polarity": "neutral"},
                    {"tpl": "定好闹钟，检查扫描枪充上电。", "polarity": "neutral"}
                ],
                "off": [
                    {"stage": "commute", "t": "回到网点交回扫描枪，把推车归位。"},
                    {"stage": "commute", "t": "路上买了份晚饭，提着往住处走。"},
                    {"stage": "home", "t": "到家卸下包裹带，肩背终于松下来。"},
                    {"stage": "home", "t": "冲了澡，把工服挂好，泡了泡脚。"},
                    {"stage": "bed", "t": "给家人打了电话，揉着发酸的腰腿躺下。"},
                    {"stage": "bed", "t": "洗漱完定好闹钟，检查扫描枪充上电。"}
                ]
            }
        },
        "mod": [
            {"tpl": "派件顺路，一路顺畅。", "polarity": "pos", "cause": False, "mood": 4, "health": 1, "level": "scene"},
            {"tpl": "客户主动好评，心里踏实。", "polarity": "pos", "cause": False, "mood": 5, "health": 0, "level": "scene"},
            {"tpl": "一趟多件顺路，效率高。", "polarity": "pos", "cause": False, "mood": 3, "health": 1, "level": "scene"},
            {"tpl": "住户递水搭把手，暖心。", "polarity": "pos", "cause": False, "mood": 2, "health": 0, "level": "scene"},
            {"tpl": "低峰整理货仓，货架整齐。", "polarity": "pos", "cause": False, "mood": 0, "health": 2, "level": "scene"},
            {"tpl": "客户拒收/抱怨，心里不痛快。", "polarity": "neg", "cause": True, "mood": -4, "health": 0, "level": "scene"},
            {"tpl": "爬楼大件，肩背发酸。", "polarity": "neg", "cause": True, "mood": 0, "health": -3, "level": "scene"},
            {"tpl": "包裹找不到/错分，来回跑。", "polarity": "neg", "cause": True, "mood": -3, "health": -1, "level": "scene"},
            {"tpl": "电话联系不上客户，干着急。", "polarity": "neg", "cause": True, "mood": -3, "health": 0, "level": "scene"},
            {"tpl": "雨天路滑，包裹要防湿。", "polarity": "neg", "cause": True, "mood": -2, "health": -1, "level": "scene"},
            {"tpl": "核对了今日派件清单。", "polarity": "neutral", "cause": False, "mood": 0, "health": 0, "level": "scene"},
            {"tpl": "打包封好退货包裹。", "polarity": "neutral", "cause": False, "mood": 0, "health": 0, "level": "scene"},
            {"tpl": "记了一笔件数和里程。", "polarity": "neutral", "cause": False, "mood": 0, "health": 0, "level": "scene"},
            {"tpl": "和同事对了交接班的件。", "polarity": "neutral", "cause": False, "mood": 0, "health": 0, "level": "scene"},
            {"tpl": "包裹外包装压损，客户要求折价。", "polarity": "neg", "cause": True, "mood": -3, "health": 0, "income": -6, "level": "scene"},
            {"tpl": "延误签收被判时效，扣了小件费。", "polarity": "neg", "cause": True, "mood": -2, "health": 0, "income": -4, "level": "scene"},
            {"tpl": "一件错分来回跑，小件提成受影响。", "polarity": "neg", "cause": True, "mood": -2, "health": -1, "income": -3, "level": "scene"},
            {"tpl": "电话联系不上客户，投诉记了一笔。", "polarity": "neg", "cause": True, "mood": -3, "health": 0, "income": -5, "level": "scene"},
            {"tpl": "网点靠墙蹲了会儿，肩背松下来一截。", "polarity": "pos", "cause": False, "mood": 2, "health": 2, "level": "scene"}
        ],
        "decisions": [
            {"id": "c1", "type": "task_conflict", "period": "noon", "time": "11:40",
             "cause": "两栋楼都有大件要上楼，时间赶。",
             "options": [
                {"label": "先送近栋大件", "result": "近栋保住，远栋稍等，件数节奏勉强压住。", "delta": {"mood": -7, "health": -4, "hours": 0, "income": -3, "units": 0}, "axis": {"rush": 1, "alone": 1}},
                {"label": "两栋都等爬楼", "result": "两单先后延误，收到投诉提示。", "delta": {"mood": -12, "health": -6, "hours": 0, "income": -8, "units": 0}, "axis": {"alone": 1}},
                {"label": "电话约送件时间", "result": "提前沟通，客户改约，两单保住。", "delta": {"mood": -3, "health": -1, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "help": 1}}
             ]},
            {"id": "c2", "type": "customer", "period": "noon", "time": "12:10",
             "cause": "客户嫌包裹破损/送得慢，当面抱怨起来。",
             "options": [
                {"label": "倾听处理补发", "result": "登记问题协调处理，客户缓和下来。", "delta": {"mood": 2, "health": -1, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "help": 1}},
                {"label": "请站点核实", "result": "上报站点跟进，自己先送下一件。", "delta": {"mood": -1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1}},
                {"label": "不争辩听着", "result": "默默听完，把情绪压下，继续送下一件。", "delta": {"mood": -4, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"alone": 1}}
             ]},
            {"id": "c3", "type": "coop", "period": "afternoon_low", "time": "15:00",
             "cause": "同事片区件爆了，问你能否帮带几个顺路件。",
             "options": [
                {"label": "帮带几件", "result": "替他分担几件，对方记下人情，自己多跑一截。", "delta": {"mood": 5, "health": -2, "hours": 0.5, "income": 0, "units": 1}, "axis": {"help": 1}},
                {"label": "先顾自己片区", "result": "手上件还没派完，先保住自己这片。", "delta": {"mood": -1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"alone": 1}},
                {"label": "挑近件搭手", "result": "挑最近一件顺路带上，其余让他自己安排。", "delta": {"mood": 2, "health": -1, "hours": 0.3, "income": 0, "units": 2}, "axis": {"run": 0.5, "help": 1}}
             ]},
            {"id": "c4", "type": "fault", "period": "evening_peak", "time": "18:30",
             "cause": "扫描枪故障/推车掉轮，扫码送货受影响。",
             "options": [
                {"label": "手动记单再补扫", "result": "想办法记录，耽误了几件的时间。", "delta": {"mood": -2, "health": -2, "hours": 0.5, "income": -4, "units": 0}, "axis": {"rush": 1}},
                {"label": "回网点换枪修车", "result": "回站点换设备再出来，登记排队安排。", "delta": {"mood": -2, "health": -2, "hours": 0.3, "income": -3, "units": 0}, "axis": {"talk": 1}},
                {"label": "先送手头件", "result": "把手上件送到，再回来处理设备。", "delta": {"mood": -3, "health": -4, "hours": 0, "income": -2, "units": 0}, "axis": {"alone": 1, "run": 1}}
             ]},
            {"id": "c5", "type": "health", "period": "forenoon", "time": "10:30",
             "cause": "一早腰/膝盖疼，还撑得住，但状态往下掉。",
             "options": [
                {"label": "咬牙继续爬楼", "result": "带病派件，硬撑着上楼，身体又往下掉一截。", "delta": {"mood": -2, "health": -6, "hours": 0, "income": 0, "units": 1}, "axis": {"alone": 1, "run": 1}},
                {"label": "歇会儿揉一揉", "result": "缓一阵再上楼，少派几件。", "delta": {"mood": 1, "health": 2, "hours": 0, "income": 0, "units": -1}, "axis": {"rest": 1}},
                {"label": "和站长报备轻片区", "result": "说明情况，排近一点的楼。", "delta": {"mood": 0, "health": 1, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "help": 1}}
             ]},
            {"id": "c6", "type": "family", "period": "morning_peak", "time": "08:50",
             "cause": "家里来电，老人/孩子有点事，需要你回去一趟。",
             "options": [
                {"label": "先派完上午再回", "result": "挂了电话继续派件，心里一直惦记着家里。", "delta": {"mood": -3, "health": -1, "hours": 0, "income": 0, "units": 0}, "axis": {"alone": 1, "run": 1}},
                {"label": "请家人先照看", "result": "电话里交代清楚，请家人先顶着，晚点再联系。", "delta": {"mood": -1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "help": 1}},
                {"label": "回去处理", "result": "提前收工回家，少跑一段，计件也少一截。", "delta": {"mood": 1, "health": 0, "hours": -2, "income": -20, "units": -4}, "axis": {"rest": 1, "help": 1}}
             ]},
            {"id": "c7", "type": "pressure", "period": "evening_peak", "time": "18:50",
             "cause": "站点催今天派件率，排名一个劲往前赶。",
             "options": [
                {"label": "跟着冲一波", "result": "多派晚件冲排名，身体透支一截。", "delta": {"mood": -2, "health": -5, "hours": 2.0, "income": 0, "units": 5}, "axis": {"run": 1, "rush": 1}},
                {"label": "按自己节奏来", "result": "不被排名推着走，派完自己片区就好。", "delta": {"mood": 0, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "沟通件量情况", "result": "说明今天情况，不硬扛着冲。", "delta": {"mood": 1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1}}
             ]},
            {"id": "c8", "type": "rule", "period": "noon", "time": "11:50",
             "cause": "为赶时间，件可以先签收后送，柜子塞不下也想先塞进去。",
             "options": [
                {"label": "守规先送再签", "result": "按流程派件签收，慢一点，心里踏实。", "delta": {"mood": 1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "rest": 1}},
                {"label": "先签后送", "result": "省了来回，也冒了投诉风险。", "delta": {"mood": -1, "health": -2, "hours": 0, "income": 2, "units": 0}, "axis": {"rush": 1, "alone": 1}},
                {"label": "不违规前提下从简", "result": "在守规矩的范围内把流程简化。", "delta": {"mood": 0, "health": -1, "hours": 0, "income": 1, "units": 0}, "axis": {"alone": 1}}
             ]},
            {"id": "c9", "type": "leisure", "period": "afternoon_low", "time": "15:30",
             "cause": "下午低峰，这段时间怎么安排？",
             "options": [
                {"label": "坐着歇会儿", "result": "缓一缓，肩背松下来。", "delta": {"mood": 4, "health": 3, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "多揽几单退货", "result": "多跑几户揽收，人也更累。", "delta": {"mood": -1, "health": -3, "hours": 0.6, "income": 0, "units": 1}, "axis": {"run": 1}},
                {"label": "就近派件", "result": "守片区，顺路派几件。", "delta": {"mood": 1, "health": -1, "hours": 0.5, "income": 0, "units": 2}, "axis": {"run": 0.5}}
             ]},
            {"id": "c10", "type": "overtime", "period": "evening_peak", "time": "19:00",
             "cause": "晚高峰件多，要不要延长在线？",
             "options": [
                {"label": "派完就收工", "result": "按计划下线，不硬撑。", "delta": {"mood": 0, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "再跑两小时", "result": "多派晚件，多结几件，身体透支。", "delta": {"mood": -2, "health": -5, "hours": 2.0, "income": 0, "units": 5}, "axis": {"run": 1}},
                {"label": "顺路帮站点同事带几件上楼", "result": "捎上同事片区几件顺路件，对方记人情，自己多爬几趟。", "delta": {"mood": 5, "health": -2, "hours": 0.5, "income": 0, "units": 1}, "axis": {"help": 1}}
             ]},
            {"id": "c11", "type": "rest", "period": "afternoon_low", "time": "15:20",
             "cause": "下午件少，网点墙边能靠一会儿，这一阵歇不歇？",
             "options": [
                {"label": "网点靠墙蹲会儿", "result": "靠着墙喘了口气，肩背松下来一截。", "delta": {"mood": 2, "health": 2, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "货车间坐两分钟喝水", "result": "坐下来翻了翻派件记录，缓了缓腰腿。", "delta": {"mood": 1, "health": 1, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "不歇，继续派件", "result": "赶着把剩余件跑完，肩背又沉一截。", "delta": {"mood": -1, "health": -2, "hours": 0, "income": 0, "units": 1}, "axis": {"run": 1, "alone": 1}}
             ]},
            {"id": "c12", "type": "leisure", "period": "night", "time": "21:30",
             "cause": "最后一件送完，网点已经关门，你回到住处，这一晚怎么过？",
             "options": [
                {"label": "洗漱完直接躺下", "result": "洗漱完躺到床上，肩背松下来，睡得踏实。", "delta": {"mood": 2, "health": 2, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "翻翻手机放松一阵", "result": "躺着刷了一阵手机，时间过去了，睡得稍晚。", "delta": {"mood": 1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"alone": 1}},
                {"label": "想想明天怎么片区", "result": "琢磨明天哪片件多先送，心里有了安排。", "delta": {"mood": -1, "health": -1, "hours": 0, "income": 0, "units": 0}, "axis": {"run": 1}}
             ]}
        ]
    },

    # ==================== 5. 流水线工人（月薪 + 加班计件） ====================
    {
        "id": "factory_worker",
        "name": "流水线工人",
        "cat": "6-01",
        "pay": {"model": "salary", "unitName": "件", "baseMonthly": 5800, "workDays": 21.75,
                "overtimePay": 1200, "baseHours": 10.0, "baseUnits": 800, "baseIncome": 230},
        "persona": [
            {"role": "流水线工人 · 女 · 38 岁 · 苏州", "sub": "外来迁入 · 已婚 · 一个孩子留守老家 · 高中",
             "tags": [["stat", "统计：性别/年龄/区域/行业"], ["prob", "概率：婚姻/子女/迁移"], ["scene", "情景：产线/节拍/事件"]]},
            {"role": "流水线工人 · 男 · 26 岁 · 佛山", "sub": "未婚 · 合租 · 中专",
             "tags": [["stat", "统计：性别/年龄/区域/行业/教育"], ["prob", "概率：婚姻/居住"], ["scene", "情景：产线/节拍/事件"]]}
        ],
        "baseline": {
            "health": 63, "mood": 60, "hours": 10.0, "income": 267, "units": 800, "deliver": "装配 800 件",
            "subHealth": "久站重复动作，腰背发僵", "subMood": "节拍单调，盼换班",
            "incomeSub": "日底薪约 ¥267 + 加班费", "hoursSub": "在岗时长含加班段", "deliverSub": "装配 800 件",
            "ordersJ": "产量中位", "hoursJ": "长于坐班", "incomeJ": "加班区间内", "deliverJ": "交付平稳",
            "conclude": "在岗约 10 小时，产出 800 件；基本工资加加班费处于区间内，重复动作和久站是主要消耗。",
            "eval": "一天围着产线节拍转，重复同一个动作千百遍；收入靠基本工资和加班费，加班多一点、结余才厚一点。"
        },
        "profile": {
            "workForm": "产线班组", "coopDensity": "高", "coopForm": "邻岗搭手", "lunch": "车间休息区板凳上",
            "pressure": "班组节拍与产量", "social": "同事", "bodyLoad": "重复动作久站"
        },
        "voices": {
            "help": {"name": "邻岗靠得住的人", "sentence": "节拍紧的时候你和邻岗互相搭手，物料工具递过来递过去。", "soul": "你替邻岗顶的这一程，产量压上来时谁往你这边看？", "line": "节拍紧的时候你和邻岗互相搭手，{units} 件里有一程是替邻岗顶的；产线上的照应，换班就散了。"},
            "talk": {"name": "会上前说明的人", "sentence": "瑕疵和待料，你先跟组长讲清楚，不把问题闷在工位上。", "soul": "你说出口的这一句，是解决了问题，还是怕担下责任？", "line": "瑕疵和待料你先跟组长讲清楚，{units} 件是这样在工序里说开的，没有闷在工位。"},
            "run": {"name": "跟着节拍赶的人", "sentence": "你顺着产线节拍把件压完，重复动作一天没停。", "soul": "多赶的这一班，换成了加班费，还是熬不住的腰背？", "line": "今天在岗 {hours} 小时、压了 {units} 件，重复动作一天没停，腰背也跟着绷着。"},
            "rest": {"name": "工间歇得住的人", "sentence": "午休你肯闭目坐一会儿，没有把加班当成默认选项。", "soul": "这片刻喘气，是偷懒，还是身体在攒明天的力气？", "line": "午休你肯闭目坐一会儿，{units} 件没有把加班当成默认选项，人还歇得住。"},
            "neutral": {"name": "稳稳上完一天线的工人", "sentence": "跟着工位把今天的件做完，节奏和班组一致。", "soul": "重复千百遍的这个动作，有多少人记得它托着谁的生活？", "line": "跟着工位把今天 {units} 件做完，节奏和班组一致，和车间多数工友的一天差不多。"}
        },
        "events": {
            "pool": {
                "action": ["上料组装", "核对工位物料", "巡检设备状态", "清点合格件", "清理工位废料", "填写质检记录"],
                "place": ["装配线工位", "原料货架", "质检台", "物料推车旁", "更衣间", "食堂"],
                "env": ["车间恒温", "机器轰鸣", "灯光发白", "班次交接", "传送带运转", "空气里有机油味"],
                "body": ["腰背发僵", "站到腿酸", "精神尚可", "手腕发木", "眼睛发涩"],
                "pos": ["产品一次合格", "产量达标", "换班顺利", "师傅搭了把手", "同岗聊天解闷", "物料及时补齐"],
                "neg": ["赶工节拍快", "产品出瑕疵返工", "物料断供待料", "重复动作手酸", "邻岗催料", "工装闷热"]
            },
            "slots": {
                "wake": [
                    {"tpl": "清早闹钟响，换上工装准备上岗。", "polarity": "neutral"},
                    {"tpl": "早饭吃得简单，喝了碗粥。", "polarity": "neutral"},
                    {"tpl": "看了眼今天排班，是长白班带加班。", "polarity": "neutral"},
                    {"tpl": "宿舍室友还没起，轻手轻脚出门。", "polarity": "neutral"},
                    {"tpl": "没睡够，{body}，在厂区门口缓了缓。", "polarity": "neg", "delta": {"health": -1}},
                    {"tpl": "打卡进场，换好工帽工牌。", "polarity": "neutral"}
                ],
                "morning_peak": [
                    {"tpl": "开班前会，组长交代今日产量和注意事项。", "polarity": "neutral"},
                    {"tpl": "到工位检查物料和工装夹具。", "polarity": "neutral"},
                    {"tpl": "传送带启动，按节拍上料组装。", "polarity": "neutral"},
                    {"tpl": "车间机器响，说话得提高嗓门。", "polarity": "neg"},
                    {"tpl": "物料堆有点乱，先归置整齐。", "polarity": "neutral"},
                    {"tpl": "班前点名核对了人数。", "polarity": "neutral"}
                ],
                "forenoon": [
                    {"tpl": "同一个动作重复一上午，手腕和腰发木。", "polarity": "neg", "delta": {"health": -1}},
                    {"tpl": "一件产品一次合格，流到下道工序。", "polarity": "neutral"},
                    {"tpl": "清点合格件，记到工位记录上。", "polarity": "neutral"},
                    {"tpl": "物料快用完，喊人补齐。", "polarity": "neutral"},
                    {"tpl": "擦了擦工位上的油污和碎屑。", "polarity": "neutral"},
                    {"tpl": "趁间隙活动了一下手腕和肩。", "polarity": "neutral"}
                ],
                "noon": [
                    {"tpl": "交接班时间到，把工位物料理清楚。", "polarity": "neutral"},
                    {"tpl": "去食堂吃饭，端着餐盘找位置。", "polarity": "neutral"},
                    {"tpl": "扒两口饭，下午产量还压着，不敢多歇。", "polarity": "neg"},
                    {"tpl": "吃完饭回工位，靠在墙边歇一会儿。", "polarity": "neutral"},
                    {"tpl": "下午产量任务又交代了一遍。", "polarity": "neutral"},
                    {"tpl": "食堂菜偏咸，喝了点水。", "polarity": "neutral"}
                ],
                "afternoon_low": [
                    {"tpl": "下午节拍放缓，手上动作照旧。", "polarity": "neutral"},
                    {"tpl": "整理了工位的废料和不合格件。", "polarity": "neutral"},
                    {"tpl": "车间里有点闷，去通风口站了站。", "polarity": "neutral"},
                    {"tpl": "看了眼今日已完成件数。", "polarity": "neutral"},
                    {"tpl": "节拍催着走，喝口水的空都少。", "polarity": "neg"},
                    {"tpl": "站久了，腰背发僵。", "polarity": "neg", "delta": {"health": -1}}
                ],
                "evening_peak": [
                    {"tpl": "晚班赶产量，节拍又提了上来。", "polarity": "neutral"},
                    {"tpl": "一批件集中下线，帮忙清点。", "polarity": "neutral"},
                    {"tpl": "站到后半班，腰腿发胀，脚底发沉。", "polarity": "neg", "delta": {"health": -1}},
                    {"tpl": "质检台抽检，自己工位的件过了一遍。", "polarity": "neutral"},
                    {"tpl": "传送带不停，手上动作不敢慢。", "polarity": "neutral"},
                    {"tpl": "重复动作久了，手腕发木。", "polarity": "neg"}
                ],
                "evening": [
                    {"tpl": "临近下班，把当日件数清点记录。", "polarity": "neutral"},
                    {"tpl": "工位打扫干净，物料归回货架。", "polarity": "neutral"},
                    {"tpl": "打卡下班，走出车间。", "polarity": "neutral"},
                    {"tpl": "拖着腿走回宿舍区，一句话都不想多说。", "polarity": "neg"},
                    {"tpl": "手机上看了眼家里消息。", "polarity": "neutral"},
                    {"tpl": "一天站下来，腿有点沉。", "polarity": "neutral"}
                ],
                "night": [
                    {"tpl": "回宿舍洗漱，换了便服。", "polarity": "neutral", "ctx": "life"},
                    {"tpl": "楼下小馆吃了点晚饭。", "polarity": "neutral", "ctx": "life"},
                    {"tpl": "给老家孩子打了个视频电话。", "polarity": "pos", "ctx": "life"},
                    {"tpl": "揉了揉发僵的腰背。", "polarity": "neutral"},
                    {"tpl": "记了今天加班几个小时。", "polarity": "neutral"},
                    {"tpl": "车间一天的机器声还在耳边。", "polarity": "neg", "delta": {"health": -1}}
                ],
                "bedtime": [
                    {"tpl": "躺下前把明天工装和工牌收好。", "polarity": "neutral"},
                    {"tpl": "刷会儿手机，看了眼老家的消息。", "polarity": "neutral"},
                    {"tpl": "腿和腰背酸，贴了贴热敷。", "polarity": "neutral"},
                    {"tpl": "算这个月加班和结余。", "polarity": "neutral"},
                    {"tpl": "定好闹钟，准备明天早班。", "polarity": "neutral"},
                    {"tpl": "熄灯前喝了杯温水。", "polarity": "neutral"}
                ],
                "off": [
                    {"stage": "commute", "t": "换下工服，出厂门，车间的嘈杂被关在身后。"},
                    {"stage": "commute", "t": "食堂打了份热饭，坐着慢慢吃完。"},
                    {"stage": "home", "t": "回到宿舍，洗漱完往床上一躺，手腕放松。"},
                    {"stage": "home", "t": "和工友聊了两句今天产量，放下工牌。"},
                    {"stage": "home", "t": "泡了脚，揉了揉腰背，重复一天的动作停住。"},
                    {"stage": "bed", "t": "定好闹钟，把明天的工服叠好放床头。"}
                ]
            }
        },
        "mod": [
            {"tpl": "产品一次合格，心里踏实。", "polarity": "pos", "cause": False, "mood": 4, "health": 1, "level": "scene"},
            {"tpl": "产量达标，一天没白忙。", "polarity": "pos", "cause": False, "mood": 4, "health": 0, "level": "scene"},
            {"tpl": "同岗聊天解闷，时间好过些。", "polarity": "pos", "cause": False, "mood": 3, "health": 0, "level": "scene"},
            {"tpl": "师傅搭把手，节奏顺下来。", "polarity": "pos", "cause": False, "mood": 2, "health": 1, "level": "scene"},
            {"tpl": "物料及时补齐，没断工。", "polarity": "pos", "cause": False, "mood": 1, "health": 0, "level": "scene"},
            {"tpl": "赶工节拍快，喘不过气。", "polarity": "neg", "cause": True, "mood": -4, "health": -2, "level": "scene"},
            {"tpl": "产品出瑕疵返工，心里愧疚。", "polarity": "neg", "cause": True, "mood": -5, "health": -1, "level": "scene"},
            {"tpl": "物料断供待料，站着等。", "polarity": "neg", "cause": True, "mood": -2, "health": 0, "level": "scene"},
            {"tpl": "重复动作手酸发木。", "polarity": "neg", "cause": True, "mood": 0, "health": -3, "level": "scene"},
            {"tpl": "工装闷热，身上出汗。", "polarity": "neg", "cause": True, "mood": -2, "health": -1, "level": "scene"},
            {"tpl": "填写了工位质检记录。", "polarity": "neutral", "cause": False, "mood": 0, "health": 0, "level": "scene"},
            {"tpl": "清点了今日合格件数。", "polarity": "neutral", "cause": False, "mood": 0, "health": 0, "level": "scene"},
            {"tpl": "归置了工位物料和废料。", "polarity": "neutral", "cause": False, "mood": 0, "health": 0, "level": "scene"},
            {"tpl": "和工友对了交接班的件。", "polarity": "neutral", "cause": False, "mood": 0, "health": 0, "level": "scene"},
            {"tpl": "一件次品返工，班组计件受了点影响。", "polarity": "neg", "cause": True, "mood": -2, "health": 0, "income": -2, "level": "scene"},
            {"tpl": "午休闭目坐了会儿，腰背缓过来一截。", "polarity": "pos", "cause": False, "mood": 2, "health": 2, "level": "scene"}
        ],
        "decisions": [
            {"id": "f1", "type": "task_conflict", "period": "noon", "time": "12:00",
             "cause": "午前一批件集中下线，节拍快，赶在交接班前做完。",
             "options": [
                {"label": "紧着节拍赶", "result": "跟着快节拍压完，身体又透支一截。", "delta": {"mood": -7, "health": -5, "hours": 0, "income": 0, "units": 10}, "axis": {"rush": 1, "run": 1}},
                {"label": "按自己节奏做", "result": "不被节拍催着跑，做完手头这批，尾件顺延。", "delta": {"mood": -3, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "喊邻岗搭手", "result": "请同岗分担，两岗一起压住产量。", "delta": {"mood": 1, "health": -2, "hours": 0, "income": 0, "units": 5}, "axis": {"talk": 1, "help": 1}}
             ]},
            {"id": "f2", "type": "customer", "period": "evening_peak", "time": "18:40",
             "cause": "质检退回一件瑕疵品，组长追问责任。",
             "options": [
                {"label": "认领并返工", "result": "认下问题重新处理，态度诚恳。", "delta": {"mood": 1, "health": -1, "hours": 0.5, "income": 0, "units": 0}, "axis": {"help": 1}},
                {"label": "说明工序情况", "result": "说明这道工序的前后情况，再一起核实。", "delta": {"mood": 0, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1}},
                {"label": "先不吭声接着干", "result": "把问题压下，心里记着这件事。", "delta": {"mood": -4, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"alone": 1}}
             ]},
            {"id": "f3", "type": "coop", "period": "afternoon_low", "time": "15:00",
             "cause": "邻岗物料没跟上，向你借工位工具或搭手。",
             "options": [
                {"label": "借工具搭手", "result": "借给他用，对方记下人情，自己稍慢一截。", "delta": {"mood": 5, "health": -1, "hours": 0.3, "income": 0, "units": 0}, "axis": {"help": 1}},
                {"label": "先顾自己工位", "result": "手上件还在流水线上，先保住自己这道。", "delta": {"mood": -1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"alone": 1}},
                {"label": "指给他去货架取", "result": "指引他自己去取物料，不耽误自己。", "delta": {"mood": 1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1}}
             ]},
            {"id": "f4", "type": "fault", "period": "forenoon", "time": "10:20",
             "cause": "工装夹具卡壳/物料混入不合格件，需要停一下处理。",
             "options": [
                {"label": "停机报修处理", "result": "停机排查，耽误了一小段节拍。", "delta": {"mood": -2, "health": -1, "hours": 0.5, "income": 0, "units": -5}, "axis": {"rush": 1}},
                {"label": "请组长来协调", "result": "上报问题，等安排处理。", "delta": {"mood": -2, "health": -1, "hours": 0.3, "income": 0, "units": -3}, "axis": {"talk": 1}},
                {"label": "边干边凑合", "result": "带着小问题继续干，隐患留到下道。", "delta": {"mood": -3, "health": -3, "hours": 0, "income": 0, "units": 0}, "axis": {"alone": 1, "run": 1}}
             ]},
            {"id": "f5", "type": "health", "period": "forenoon", "time": "09:40",
             "cause": "一早腰/腿不舒服，还撑得住，但状态往下掉。",
             "options": [
                {"label": "咬牙站到下班", "result": "带病站班硬撑，身体又往下掉一截。", "delta": {"mood": -2, "health": -6, "hours": 0, "income": 0, "units": 0}, "axis": {"alone": 1, "run": 1}},
                {"label": "工间歇会儿揉一揉", "result": "工间活动一下再上岗，少做几件。", "delta": {"mood": 1, "health": 2, "hours": 0, "income": 0, "units": -5}, "axis": {"rest": 1}},
                {"label": "和组长报备调轻岗", "result": "说明情况，排轻一点的工位。", "delta": {"mood": 0, "health": 1, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "help": 1}}
             ]},
            {"id": "f6", "type": "family", "period": "morning_peak", "time": "08:40",
             "cause": "老家来电，孩子/老人有点事，需要你多惦记。",
             "options": [
                {"label": "先上完班再联系", "result": "挂了电话继续上岗，心里一直惦记着家里。", "delta": {"mood": -3, "health": -1, "hours": 0, "income": 0, "units": 0}, "axis": {"alone": 1, "run": 1}},
                {"label": "电话里交代家人", "result": "电话里交代清楚，请家人先顶着，晚点再打回去。", "delta": {"mood": -1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "help": 1}},
                {"label": "请假回去处理", "result": "请假离岗，少上一段班，加班也少一截。", "delta": {"mood": 1, "health": 0, "hours": -2, "income": -22, "units": -10}, "axis": {"rest": 1, "help": 1}}
             ]},
            {"id": "f7", "type": "pressure", "period": "evening_peak", "time": "18:30",
             "cause": "组长催今晚把产量冲完，连着赶几个加班。",
             "options": [
                {"label": "跟着冲加班", "result": "多守晚段赶产量，身体透支一截。", "delta": {"mood": -2, "health": -5, "hours": 2.0, "income": 0, "units": 10}, "axis": {"run": 1, "rush": 1}},
                {"label": "按计划下班", "result": "不被产量推着走，到点就下。", "delta": {"mood": 0, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "说明情况请调", "result": "说明身体和进度，不硬扛着加班。", "delta": {"mood": 1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1}}
             ]},
            {"id": "f8", "type": "rule", "period": "forenoon", "time": "10:10",
             "cause": "为赶节拍，瑕疵件想先往下流，记录可以后补。",
             "options": [
                {"label": "守规先检再流", "result": "按规程检查记录，慢一点，心里踏实。", "delta": {"mood": 1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "rest": 1}},
                {"label": "先流后补记录", "result": "省了手续，也埋了质量隐患。", "delta": {"mood": -1, "health": -2, "hours": 0, "income": 2, "units": 0}, "axis": {"rush": 1, "alone": 1}},
                {"label": "不违规前提下从简", "result": "在守规矩的范围内把动作简化。", "delta": {"mood": 0, "health": -1, "hours": 0, "income": 1, "units": 0}, "axis": {"alone": 1}}
             ]},
            {"id": "f9", "type": "leisure", "period": "noon", "time": "12:30",
             "cause": "午休这段时间怎么安排？",
             "options": [
                {"label": "坐着歇会儿", "result": "闭目养神，腰背松下来。", "delta": {"mood": 4, "health": 3, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "多干点备料活", "result": "提前备下午料，站得更久。", "delta": {"mood": -1, "health": -2, "hours": 0.5, "income": 0, "units": 0}, "axis": {"run": 1}},
                {"label": "和工友聊聊天", "result": "坐着唠两句家常，缓一缓。", "delta": {"mood": 3, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1}}
             ]},
            {"id": "f10", "type": "overtime", "period": "evening", "time": "19:00",
             "cause": "今天产量还差一截，要不要留下来加班？",
             "options": [
                {"label": "到点下班", "result": "按排班走人，不勉强。", "delta": {"mood": 0, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "加两小时班", "result": "多赶产量，加班费多些，身体更累。", "delta": {"mood": -2, "health": -5, "hours": 2.0, "income": 0, "units": 10}, "axis": {"run": 1}},
                {"label": "替累了的工友盯一段工位", "result": "接手邻岗一段工位，配合班组压完产量，对方记了人情。", "delta": {"mood": 5, "health": -2, "hours": 0.5, "income": 0, "units": 5}, "axis": {"help": 1}}
             ]},
            {"id": "f11", "type": "rest", "period": "noon", "time": "12:40",
             "cause": "午休这几十分钟，车间里只有板凳和靠墙的位置，你怎么歇？",
             "options": [
                {"label": "休息室板凳闭目坐会儿", "result": "闭目养神，腰背缓过来一截。", "delta": {"mood": 2, "health": 2, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "工位靠墙站着缓一缓", "result": "活动了下手腕和肩，换口气。", "delta": {"mood": 1, "health": 1, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "不歇，接着备下午料", "result": "提前把下午料备上，站得更久一截。", "delta": {"mood": -1, "health": -2, "hours": 0, "income": 0, "units": 0}, "axis": {"run": 1}}
             ]},
            {"id": "f12", "type": "leisure", "period": "night", "time": "21:30",
             "cause": "走出车间，路灯已经亮着，这一晚怎么安排？",
             "options": [
                {"label": "回宿舍歇下", "result": "换下工装，回宿舍洗漱躺下，站了一天的腿缓过来。", "delta": {"mood": 2, "health": 2, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "跟工友去夜市转转", "result": "跟工友一块儿吃点东西、坐坐，人热闹些。", "delta": {"mood": 1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "help": 1}},
                {"label": "惦记明早上工", "result": "想着明天几点上工、哪条线，提前有个数。", "delta": {"mood": -1, "health": -1, "hours": 0, "income": 0, "units": 0}, "axis": {"run": 1}}
             ]}
        ]
    },

    # ==================== 6. 行政文员（固定月薪 · 坐班） ====================
    {
        "id": "office_clerk",
        "name": "行政文员",
        "cat": "3-03",
        "pay": {"model": "salary", "unitName": "份", "baseMonthly": 7200, "workDays": 21.75,
                "baseHours": 8.0, "baseUnits": 15, "baseIncome": 276},
        "persona": [
            {"role": "行政文员 · 女 · 25 岁 · 成都", "sub": "未婚 · 独居租房 · 大专",
             "tags": [["stat", "统计：性别/年龄/区域/行业/教育"], ["prob", "概率：婚姻/居住"], ["scene", "情景：台账/会议/事件"]]},
            {"role": "行政文员 · 男 · 34 岁 · 郑州", "sub": "已婚 · 一个学龄前子女 · 与家人同住 · 本科",
             "tags": [["stat", "统计：性别/年龄/区域/行业"], ["prob", "概率：婚姻/子女"], ["scene", "情景：台账/会议/事件"]]}
        ],
        "baseline": {
            "health": 70, "mood": 68, "hours": 8.0, "income": 331, "units": 15, "deliver": "处理 15 份材料",
            "subHealth": "久坐，腰背眼睛发酸", "subMood": "节奏平稳，偶有琐碎",
            "incomeSub": "日底薪约 ¥331，固定月薪", "hoursSub": "坐班时长含会议", "deliverSub": "处理 15 份材料",
            "ordersJ": "事务量中位", "hoursJ": "标准坐班", "incomeJ": "月薪区间内", "deliverJ": "交付平稳",
            "conclude": "坐班约 8 小时，处理材料 15 份；月薪折算处于区间内，消耗主要来自久坐和琐碎事务。",
            "eval": "一天对着表格、文件和电话，杂事穿插着来；收入相对固定，时间被会议和临时任务切成一段一段。"
        },
        "profile": {
            "workForm": "坐班内勤", "coopDensity": "中", "coopForm": "事务分担", "lunch": "工位靠椅上",
            "pressure": "台账考勤与临时任务", "social": "同事、来访", "bodyLoad": "久坐"
        },
        "voices": {
            "help": {"name": "肯分担事务的人", "sentence": "同事忙不过来，你搭把手录一份表、核一份材料，事务上互相补位。", "soul": "你替人分担的这一份，台账堆上来时谁替你分？", "line": "同事忙不过来你搭把手录一份表、核一份材料，{units} 份里有一份是替别人分的；台账上的补位，忙完就过去了。"},
            "talk": {"name": "先沟通流程的人", "sentence": "材料、流程有疑问，你先上前问清核对，不自己闷头猜。", "soul": "你守住的这份材料，是岗位的职责，还是不想将就的那条线？", "line": "材料、流程有疑问你先上前问清核对，{units} 份是这样按流程理清的，没有自己闷头猜。"},
            "run": {"name": "赶着收尾的人", "sentence": "你把报表和材料往前赶，久坐一天对着屏幕。", "soul": "多赶的这一份，换来了表扬，还是又压上来的杂事？", "line": "今天坐了 {hours} 小时、处理了 {units} 份材料，对着屏幕久坐一天，肩颈也跟着紧着。"},
            "rest": {"name": "坐得住也歇得住的人", "sentence": "午休你肯起身走走眯一会儿，没把待办排满整天。", "soul": "这片刻离开工位，是喘口气，还是肩颈在提醒你？", "line": "午休你肯起身走走眯一会儿，{units} 份没有把待办排满整天，脑子还松得下来。"},
            "neutral": {"name": "稳稳处理一天事务的文员", "sentence": "把今天的台账和材料一件件理清，按部就班。", "soul": "经你手归档的这些材料，有多少人翻到时会想起你？", "line": "把今天 {units} 份台账材料理清，按部就班，和办公室多数文员的一天差不多。"}
        },
        "events": {
            "pool": {
                "action": ["整理归档文件", "核对考勤报表", "接听转接来电", "准备会议材料", "录入台账数据", "装订纸质材料"],
                "place": ["工位", "会议室", "档案室", "前台接待区", "打印间", "茶水间"],
                "env": ["办公室安静", "空调温度适宜", "阳光从窗户进来", "走廊有人经过", "电脑屏幕亮着", "打印机在响"],
                "body": ["眼睛发涩", "腰背有点僵", "精神尚可", "嗓子发干", "脑子还清醒"],
                "pos": ["报表一次通过", "同事客气道谢", "会议准备顺利", "事情按时收尾", "组长肯定", "资料找得快"],
                "neg": ["多个表格要对", "来电反复转接", "文件堆成山", "久坐腰酸", "临时加任务", "报表数字对不上"]
            },
            "slots": {
                "wake": [
                    {"tpl": "早起洗漱，准备出门上班。", "polarity": "neutral"},
                    {"tpl": "出门前看了眼天气，带了伞。", "polarity": "neutral"},
                    {"tpl": "早饭在地铁/路上买了豆浆包子。", "polarity": "neutral"},
                    {"tpl": "挤完早高峰地铁，一身闷汗到工位。", "polarity": "neg"},
                    {"tpl": "没睡够，{body}，在工位缓了缓。", "polarity": "neg", "delta": {"health": -1}},
                    {"tpl": "换好通勤装，拎上电脑包。", "polarity": "neutral"}
                ],
                "morning_peak": [
                    {"tpl": "到公司打卡，开电脑整理今天待办。", "polarity": "neutral"},
                    {"tpl": "泡杯热水，翻了翻邮件和消息。", "polarity": "neutral"},
                    {"tpl": "组长交代今天的报表和会议安排。", "polarity": "neutral"},
                    {"tpl": "把桌上文件归置整齐。", "polarity": "neutral"},
                    {"tpl": "一摞表格堆过来，催着要今天出。", "polarity": "neg"},
                    {"tpl": "打印好今天要用的材料。", "polarity": "neutral"}
                ],
                "forenoon": [
                    {"tpl": "对着台账录入数据，一项项核对。", "polarity": "neutral"},
                    {"tpl": "整理上周归档的文件，编号入册。", "polarity": "neutral"},
                    {"tpl": "接听来电，帮着转接登记。", "polarity": "neutral"},
                    {"tpl": "表格翻了几遍还是对不平，头有点胀。", "polarity": "neg"},
                    {"tpl": "去档案室翻找一份旧材料。", "polarity": "neutral"},
                    {"tpl": "趁间隙活动了一下肩颈。", "polarity": "neutral"}
                ],
                "noon": [
                    {"tpl": "到点去食堂/附近餐厅吃饭。", "polarity": "neutral"},
                    {"tpl": "扒两口饭，下午还有材料要赶。", "polarity": "neg"},
                    {"tpl": "饭后回工位，靠椅上眯一会儿。", "polarity": "neutral"},
                    {"tpl": "下午要开会，提前把材料备好。", "polarity": "neutral"},
                    {"tpl": "回了几条工作消息。", "polarity": "neutral"},
                    {"tpl": "午饭偏咸，喝了点水。", "polarity": "neutral"}
                ],
                "afternoon_low": [
                    {"tpl": "下午会议开始，记下纪要要点。", "polarity": "neutral"},
                    {"tpl": "整理会议待办，分到对应条目。", "polarity": "neutral"},
                    {"tpl": "把归档材料装订好放回架子。", "polarity": "neutral"},
                    {"tpl": "看了眼今天已完成的事项。", "polarity": "neutral"},
                    {"tpl": "临时来一份材料，插到待办前面。", "polarity": "neg"},
                    {"tpl": "久坐之后站起来接了杯水。", "polarity": "neutral"}
                ],
                "evening_peak": [
                    {"tpl": "下班前集中收尾，核对今日材料。", "polarity": "neutral"},
                    {"tpl": "报表来回改了两版，才提交上去。", "polarity": "neg"},
                    {"tpl": "帮同事找了份旧档案。", "polarity": "neutral"},
                    {"tpl": "把明天要跟的事项记到备忘。", "polarity": "neutral"},
                    {"tpl": "临时加的任务还剩一点尾。", "polarity": "neutral"},
                    {"tpl": "久坐一天，腰和眼睛发酸发胀。", "polarity": "neg", "delta": {"health": -1}}
                ],
                "evening": [
                    {"tpl": "收拾工位，关掉电脑和打印机。", "polarity": "neutral"},
                    {"tpl": "手上还有份材料，再核对一遍。", "polarity": "neutral"},
                    {"tpl": "和同事在电梯里聊了两句。", "polarity": "neutral"},
                    {"tpl": "一天坐下来，腰背有点僵。", "polarity": "neutral"},
                    {"tpl": "整理明天要交的材料。", "polarity": "neutral"},
                    {"tpl": "路上回了条工作消息。", "polarity": "neutral"}
                ],
                "night": [
                    {"tpl": "揉了揉发僵的肩颈和腰。", "polarity": "neutral"},
                    {"tpl": "把明天要交的材料在脑子里过一遍。", "polarity": "neutral"},
                    {"tpl": "办公室一天的琐碎还在脑子里转。", "polarity": "neg", "delta": {"health": -1}},
                    {"tpl": "到家放下包，先歇一会儿。", "polarity": "neutral", "ctx": "life"},
                    {"tpl": "自己做了点简单晚饭。", "polarity": "neutral", "ctx": "life"},
                    {"tpl": "给家里人发了条消息。", "polarity": "pos", "ctx": "life"}
                ],
                "bedtime": [
                    {"tpl": "洗漱完躺下，放松了一下眼睛。", "polarity": "neutral"},
                    {"tpl": "刷会儿手机，看了眼明天日程。", "polarity": "neutral"},
                    {"tpl": "把通勤包和工牌收拾好。", "polarity": "neutral"},
                    {"tpl": "和家人聊了两句家常。", "polarity": "pos"},
                    {"tpl": "定好闹钟，准备明天上班。", "polarity": "neutral"},
                    {"tpl": "熄灯前喝了杯温水。", "polarity": "neutral"}
                ],
                "off": [
                    {"stage": "commute", "t": "关了电脑，把材料归进柜子，台灯灭掉。"},
                    {"stage": "commute", "t": "走出写字楼，夜里的风让人清醒一截。"},
                    {"stage": "commute", "t": "顺路去超市买了点菜。"},
                    {"stage": "home", "t": "到家放下包，先歇一会儿。"},
                    {"stage": "home", "t": "自己做了点简单晚饭。"},
                    {"stage": "home", "t": "到家吃了口热的，肩颈靠在沙发上。"},
                    {"stage": "home", "t": "洗漱完，翻了两页书，眼睛从屏幕上移开。"},
                    {"stage": "home", "t": "给家人回了消息，揉了揉酸胀的脖子。"},
                    {"stage": "bed", "t": "定好闹钟，把明天要带的文件整理好。"}
                ]
            }
        },
        "mod": [
            {"tpl": "报表一次通过，心里踏实。", "polarity": "pos", "cause": False, "mood": 4, "health": 0, "level": "scene"},
            {"tpl": "同事道谢，关系融洽。", "polarity": "pos", "cause": False, "mood": 3, "health": 0, "level": "scene"},
            {"tpl": "会议材料准备顺利。", "polarity": "pos", "cause": False, "mood": 2, "health": 0, "level": "scene"},
            {"tpl": "事情按时收尾，一天轻松些。", "polarity": "pos", "cause": False, "mood": 3, "health": 1, "level": "scene"},
            {"tpl": "资料找得快，没耽误事。", "polarity": "pos", "cause": False, "mood": 2, "health": 0, "level": "scene"},
            {"tpl": "多个表格要对，脑子发紧。", "polarity": "neg", "cause": True, "mood": -3, "health": 0, "level": "scene"},
            {"tpl": "来电反复转接，琐碎。", "polarity": "neg", "cause": True, "mood": -2, "health": 0, "level": "scene"},
            {"tpl": "文件堆成山，理不清。", "polarity": "neg", "cause": True, "mood": -3, "health": 0, "level": "scene"},
            {"tpl": "久坐腰酸肩僵。", "polarity": "neg", "cause": True, "mood": 0, "health": -3, "level": "scene"},
            {"tpl": "报表数字对不上，反复核。", "polarity": "neg", "cause": True, "mood": -4, "health": -1, "level": "scene"},
            {"tpl": "整理了今日归档清单。", "polarity": "neutral", "cause": False, "mood": 0, "health": 0, "level": "scene"},
            {"tpl": "录入了台账数据。", "polarity": "neutral", "cause": False, "mood": 0, "health": 0, "level": "scene"},
            {"tpl": "核对了考勤和材料份数。", "polarity": "neutral", "cause": False, "mood": 0, "health": 0, "level": "scene"},
            {"tpl": "记下了会议待办条目。", "polarity": "neutral", "cause": False, "mood": 0, "health": 0, "level": "scene"},
            {"tpl": "靠椅眯了一刻钟，眼睛和腰松下来一截。", "polarity": "pos", "cause": False, "mood": 2, "health": 2, "level": "scene"}
        ],
        "decisions": [
            {"id": "o1", "type": "task_conflict", "period": "forenoon", "time": "10:20",
             "cause": "报表和归档两件事都要上午交，时间挤在一起。",
             "options": [
                {"label": "先赶报表", "result": "先把报表交掉，归档顺延到下午。", "delta": {"mood": -3, "health": -2, "hours": 0, "income": 0, "units": 1}, "axis": {"rush": 1}},
                {"label": "两件都慢慢做", "result": "按顺序一件件来，临交都有点紧。", "delta": {"mood": -5, "health": -2, "hours": 0.3, "income": 0, "units": 0}, "axis": {"alone": 1}},
                {"label": "找同事分工", "result": "请同事分担一部分归档，两件一起压住。", "delta": {"mood": 1, "health": 0, "hours": 0, "income": 0, "units": 1}, "axis": {"talk": 1, "help": 1}}
             ]},
            {"id": "o2", "type": "customer", "period": "noon", "time": "12:10",
             "cause": "一位来访/来电人员对流程或材料不满，语气急。",
             "options": [
                {"label": "耐心解释流程", "result": "把所需材料和步骤说清，对方缓和下来。", "delta": {"mood": 2, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "help": 1}},
                {"label": "上报主管处理", "result": "请主管接手，自己先顾手头事。", "delta": {"mood": -1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1}},
                {"label": "按规定回应", "result": "照规矩回应，不多解释，继续手头事。", "delta": {"mood": -3, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"alone": 1}}
             ]},
            {"id": "o3", "type": "coop", "period": "afternoon_low", "time": "15:00",
             "cause": "同事忙不过来，请你帮带录入一份表格。",
             "options": [
                {"label": "帮着录完", "result": "替他分担一份，对方记下人情，自己多忙一阵。", "delta": {"mood": 5, "health": -1, "hours": 0.4, "income": 0, "units": 1}, "axis": {"help": 1}},
                {"label": "先顾自己待办", "result": "手上材料还没处理完，先保自己这片。", "delta": {"mood": -1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"alone": 1}},
                {"label": "教他自己录", "result": "把操作方法告诉他，让他自己处理。", "delta": {"mood": 1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1}}
             ]},
            {"id": "o4", "type": "fault", "period": "evening_peak", "time": "17:30",
             "cause": "发现一份材料填错/归档错位，需要翻找核对。",
             "options": [
                {"label": "当天更正归档", "result": "翻找核对后更正，晚走一小段。", "delta": {"mood": -2, "health": -1, "hours": 0.5, "income": 0, "units": 0}, "axis": {"rush": 1}},
                {"label": "请主管一起核", "result": "上报情况，一起核对处理。", "delta": {"mood": -2, "health": 0, "hours": 0.3, "income": 0, "units": 0}, "axis": {"talk": 1}},
                {"label": "先记下改天改", "result": "问题先记下，明天再处理，心里记着。", "delta": {"mood": -3, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"alone": 1}}
             ]},
            {"id": "o5", "type": "health", "period": "forenoon", "time": "10:30",
             "cause": "一早眼睛/腰不舒服，还撑得住，但状态往下掉。",
             "options": [
                {"label": "硬撑到下班", "result": "带病坐班，硬盯着屏幕，身体又往下掉一截。", "delta": {"mood": -2, "health": -5, "hours": 0, "income": 0, "units": 0}, "axis": {"alone": 1, "run": 1}},
                {"label": "起身活动喝水", "result": "起来活动一下眼睛和腰，少做几份。", "delta": {"mood": 1, "health": 2, "hours": 0, "income": 0, "units": -1}, "axis": {"rest": 1}},
                {"label": "和主管报备晚交", "result": "说明情况，材料稍微晚一点交。", "delta": {"mood": 0, "health": 1, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "help": 1}}
             ]},
            {"id": "o6", "type": "family", "period": "morning_peak", "time": "08:50",
             "cause": "家里来电，孩子/老人有点事，需要你多惦记。",
             "options": [
                {"label": "先上完班再联系", "result": "挂了电话继续忙，心里一直惦记着家里。", "delta": {"mood": -3, "health": -1, "hours": 0, "income": 0, "units": 0}, "axis": {"alone": 1, "run": 1}},
                {"label": "请家人先照看", "result": "电话里交代清楚，请家人先顶着，晚点再联系。", "delta": {"mood": -1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "help": 1}},
                {"label": "请假回去处理", "result": "请假离岗，少上一段班，材料顺延。", "delta": {"mood": 1, "health": 0, "hours": -2, "income": -20, "units": -2}, "axis": {"rest": 1, "help": 1}}
             ]},
            {"id": "o7", "type": "pressure", "period": "evening_peak", "time": "17:20",
             "cause": "主管催今晚把材料整理完，明天一早要用。",
             "options": [
                {"label": "留下来赶完", "result": "加班收尾，身体透支一截。", "delta": {"mood": -2, "health": -4, "hours": 2.0, "income": 0, "units": 2}, "axis": {"run": 1, "rush": 1}},
                {"label": "按自己节奏交", "result": "不被催促推着走，能交多少交多少。", "delta": {"mood": 0, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "沟通分部分担", "result": "说明进度，请协调人手分担。", "delta": {"mood": 1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1}}
             ]},
            {"id": "o8", "type": "rule", "period": "forenoon", "time": "10:10",
             "cause": "为省事，材料可以先批后补，台账记录可以简化。",
             "options": [
                {"label": "守规按流程", "result": "按流程办理记录，慢一点，心里踏实。", "delta": {"mood": 1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "rest": 1}},
                {"label": "先办后补手续", "result": "省了手续，也埋了台账不清的隐患。", "delta": {"mood": -1, "health": -1, "hours": 0, "income": 2, "units": 0}, "axis": {"rush": 1, "alone": 1}},
                {"label": "不违规前提下从简", "result": "在守规矩的范围内把流程简化。", "delta": {"mood": 0, "health": 0, "hours": 0, "income": 1, "units": 0}, "axis": {"alone": 1}}
             ]},
            {"id": "o9", "type": "leisure", "period": "noon", "time": "12:40",
             "cause": "午休这段时间怎么安排？",
             "options": [
                {"label": "靠椅歇会儿", "result": "闭目养神，腰背松下来。", "delta": {"mood": 4, "health": 3, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "提前备下午材料", "result": "多整理下午材料，坐得更久。", "delta": {"mood": -1, "health": -2, "hours": 0.5, "income": 0, "units": 1}, "axis": {"run": 1}},
                {"label": "下楼走走", "result": "出去透透气，活动一下。", "delta": {"mood": 3, "health": 2, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}}
             ]},
            {"id": "o10", "type": "overtime", "period": "evening", "time": "18:00",
             "cause": "手头还有尾事，要不要留下来加班？",
             "options": [
                {"label": "到点下班", "result": "按点走人，明天再收尾。", "delta": {"mood": 0, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "加两小时班", "result": "把尾事赶完，身体更累。", "delta": {"mood": -2, "health": -4, "hours": 2.0, "income": 0, "units": 2}, "axis": {"run": 1}},
                {"label": "帮同事分担一份材料", "result": "接手同事一份材料收尾，对方记了人情，自己多忙一阵。", "delta": {"mood": 5, "health": -1, "hours": 0.5, "income": 0, "units": 1}, "axis": {"help": 1}}
             ]},
            {"id": "o11", "type": "rest", "period": "noon", "time": "12:50",
             "cause": "午休这一阵，工位靠椅和茶水间都空着，你怎么歇？",
             "options": [
                {"label": "靠椅上眯一会儿", "result": "闭目养神，眼睛和腰松下来一截。", "delta": {"mood": 2, "health": 2, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "茶水间站着透透气", "result": "出去接杯水、走两步，肩颈活动开。", "delta": {"mood": 1, "health": 1, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "不歇，接着处理材料", "result": "赶着把材料清完，久坐又紧了一截。", "delta": {"mood": -1, "health": -2, "hours": 0, "income": 0, "units": 1}, "axis": {"run": 1, "alone": 1}}
             ]},
            {"id": "o12", "type": "leisure", "period": "night", "time": "21:30",
             "cause": "关上电脑离开公司，楼道已经安静，这一晚怎么安排？",
             "options": [
                {"label": "回家做饭早点休息", "result": "到家简单做点吃的，收拾完躺下，脑子松下来。", "delta": {"mood": 2, "health": 2, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "约朋友同事小聚", "result": "跟朋友出去吃了顿、聊了聊，心情舒展。", "delta": {"mood": 1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "help": 1}},
                {"label": "把没做完的事理理", "result": "回家又翻了翻没处理完的表格，心里记着待办。", "delta": {"mood": -1, "health": -1, "hours": 0, "income": 0, "units": 0}, "axis": {"run": 1}}
             ]}
        ]
    },
    # ==================== 7. 公务员（机关科员，月薪·编制·稳定坐班） ====================
    {
        "id": "civil_servant",
        "name": "机关科员",
        "cat": "2-02",
        "pay": {"model": "salary", "unitName": "事项", "baseMonthly": 9000, "workDays": 21.75,
                "baseHours": 8.0, "baseUnits": 12, "baseIncome": 322},
        "persona": [
            {"role": "机关科员 · 男 · 29 岁 · 省会", "sub": "本科 · 未婚 · 租房 · 本地人",
             "tags": [["stat", "统计：性别/年龄/区域/学历/行业"], ["prob", "概率：婚姻/居住"], ["scene", "情景：材料/接待/事件"]]},
            {"role": "机关科员 · 女 · 35 岁 · 地市", "sub": "已婚 · 一个学龄子女 · 与家人同住 · 本科",
             "tags": [["stat", "统计：性别/年龄/区域/学历/行业"], ["prob", "概率：婚姻/子女"], ["scene", "情景：材料/接待/事件"]]}
        ],
        "baseline": {
            "health": 72, "mood": 68, "hours": 8.0, "income": 414, "units": 12, "deliver": "办结事项 12 件",
            "subHealth": "久坐为主，腰背略有酸胀", "subMood": "节奏平稳，偶有琐碎烦心",
            "incomeSub": "日底薪约 ¥414（月薪按日折算）", "hoursSub": "坐班时长含会议与接待", "deliverSub": "办结事项 12 件",
            "ordersJ": "事项中位", "hoursJ": "标准坐班", "incomeJ": "事业编制区间内", "deliverJ": "办理平稳",
            "conclude": "坐班约 8 小时，办结事项处于中位；收入以固定基薪为主，当天按流程推进，节奏平稳。",
            "eval": "一天大半在科室和窗口之间，材料、接待、报表来回转；收入靠编制内基薪，稳定性强，浮动空间不大。"
        },
        "profile": {
            "workForm": "机关坐班", "coopDensity": "中", "coopForm": "科室内协办与材料会签", "lunch": "科室茶水间的座位上",
            "pressure": "材料报送与群众接待", "social": "同事、办事群众", "bodyLoad": "久坐办公"
        },
        "voices": {
            "help": {"name": "科室内搭把手的人", "sentence": "同事忙不过来时你协办一份材料、顶一阵窗口，大家互相补台。", "soul": "你替同事接的这几桩事，哪天手上堆忙谁来替你？", "line": "忙时你替同事协办材料、顶一阵窗口，{units} 件里有一桩是帮科室分担的；科室里的人情，换班时才记得起来。"},
            "talk": {"name": "先把话说清的人", "sentence": "群众有情绪，你先把政策和流程讲明白，把争执换成解释。", "soul": "这一桩办理的顺，是耐心讲出来的，还是材料本身就好办？", "line": "群众有情绪，你先把政策和流程讲清楚，{units} 件的沟通是你一句句说明白的。"},
            "run": {"name": "推着材料走的人", "sentence": "你把进度压在报送和办结上，一桩接一桩往前赶。", "soul": "赶出来的这几件，是办结了实事，还是只走完了流程？", "line": "今天坐了 {hours} 小时、办结 {units} 件，进度压在报送和流程上，一桩接一桩往前推。"},
            "rest": {"name": "坐得住也歇得住的人", "sentence": "午休你肯离开工位缓一缓，没把连轴转当成常态。", "soul": "这片刻歇着，是喘口气，还是腰在提醒你别再久坐？", "line": "午休你肯离开工位缓一缓，{units} 件没有硬扛满，状态还收得住。"},
            "neutral": {"name": "稳稳办完一天的科员", "sentence": "按流程把今天的事项办结，不急不躁。", "soul": "你归档的这些材料，在多少人的办事经历里只是一次办结？", "line": "按流程办完今天 {units} 件，不急不躁，和机关里多数科员的一天差不多。"}
        },
        "events": {
            "pool": {
                "action": ["核对台账", "整理归档材料", "填报统计报表", "对接会签流程", "接听咨询电话", "装订卷宗"],
                "place": ["科室办公室", "办事窗口", "档案室", "会议室", "走廊", "接待处"],
                "env": ["天有点凉", "刚下过雨", "办公室空调不热", "出着太阳", "天色擦黑", "楼里人不多"],
                "body": ["腰背发酸", "精神尚可", "眼睛发涩", "脑子清楚", "肩颈发紧"],
                "pos": ["办事群众连声道谢", "材料一次会签通过", "同事帮着带了份早饭", "窗口办理顺畅", "收到一句认可", "报表提前交上去"],
                "neg": ["群众对结果不满意", "材料被退回修改", "电话咨询接连不断", "报表数据对不上", "久坐腰发硬", "临时通知加班"]
            },
            "slots": {
                "wake": [
                    {"tpl": "闹钟响后起身，洗漱完赶通勤。", "polarity": "neutral"},
                    {"tpl": "楼下买了份早点，顺路走到单位。", "polarity": "neutral"},
                    {"tpl": "{pos}", "polarity": "pos"},
                    {"tpl": "到科室先{action}，看了眼今日日程。", "polarity": "neutral"},
                    {"tpl": "手机弹出天气，{env}。", "polarity": "neutral"},
                    {"tpl": "昨晚没睡足，到工位还发懵，先泡了杯茶。", "polarity": "neg", "delta": {"health": -2}}
                ],
                "morning_peak": [
                    {"tpl": "科室早会交代当天事项，领了几份材料。", "polarity": "neutral"},
                    {"tpl": "窗口开放，陆续有群众进来办事。", "polarity": "neutral"},
                    {"tpl": "{place}，你{action}。", "polarity": "neutral"},
                    {"tpl": "同事递来一份会签材料，请帮忙核对。", "polarity": "neutral"},
                    {"tpl": "电话响个不停，多是咨询办理条件。", "polarity": "neg"},
                    {"tpl": "{pos}", "polarity": "pos"}
                ],
                "forenoon": [
                    {"tpl": "接待一位办事群众，逐条说明办理条件。", "polarity": "neutral"},
                    {"tpl": "整理一摞台账，把缺的材料补齐。", "polarity": "neutral"},
                    {"tpl": "{place}，你{action}。", "polarity": "neutral"},
                    {"tpl": "报送前又核对了一遍数据，怕出错。", "polarity": "neutral"},
                    {"tpl": "{pos}", "polarity": "pos"},
                    {"tpl": "材料被退回来一处修改，得重新整理。", "polarity": "neg"}
                ],
                "noon": [
                    {"tpl": "食堂吃饭，和邻桌同事聊了聊家常。", "polarity": "neutral"},
                    {"tpl": "回工位歇了会儿，{body}。", "polarity": "neutral"},
                    {"tpl": "没来得及午休，又接了个咨询电话。", "polarity": "neg"},
                    {"tpl": "{pos}", "polarity": "pos"},
                    {"tpl": "翻了翻手机，回了条家里消息。", "polarity": "neutral"},
                    {"tpl": "把上午没归档的材料先理齐。", "polarity": "neutral"}
                ],
                "afternoon_low": [
                    {"tpl": "按反馈修改一份材料，逐条核对。", "polarity": "neutral"},
                    {"tpl": "接到会议通知，记了下时间地点。", "polarity": "neutral"},
                    {"tpl": "{place}整理档案，{body}。", "polarity": "neutral"},
                    {"tpl": "同事请假，请你帮忙顶一阵窗口。", "polarity": "neutral"},
                    {"tpl": "{pos}", "polarity": "pos"},
                    {"tpl": "报表几处数据对不上，翻记录核对。", "polarity": "neg"}
                ],
                "evening_peak": [
                    {"tpl": "下班前汇总当天办理情况，填报表。", "polarity": "neutral"},
                    {"tpl": "同事过来请教一份材料的写法。", "polarity": "neutral"},
                    {"tpl": "{pos}", "polarity": "pos"},
                    {"tpl": "领导催问一份材料的进度。", "polarity": "neg"},
                    {"tpl": "窗口临近下班，又进来一位群众。", "polarity": "neutral"},
                    {"tpl": "把没归档的卷宗先收好。", "polarity": "neutral"}
                ],
                "evening": [
                    {"tpl": "临近下班，手头还有一份材料没收尾。", "polarity": "neutral"},
                    {"tpl": "留下来把当天报表核对完，办公室安静下来。", "polarity": "neutral"},
                    {"tpl": "同事过来请教一份材料的写法。", "polarity": "neutral"},
                    {"tpl": "窗口临近下班，又进来一位办事群众。", "polarity": "neutral"},
                    {"tpl": "把当天待办事项在本子上列了一遍。", "polarity": "neutral"},
                    {"tpl": "{env}，裹了裹外套。", "polarity": "neutral"}
                ],
                "night": [
                    {"tpl": "看了眼待办，把明天要带的材料记下。", "polarity": "neutral"},
                    {"tpl": "久坐一天，腰有点发硬，活动了下。", "polarity": "neg", "delta": {"health": -2}},
                    {"tpl": "到家放下包，松了口气。", "polarity": "neutral", "ctx": "life"},
                    {"tpl": "做饭或热了点剩菜，慢慢吃。", "polarity": "neutral", "ctx": "life"},
                    {"tpl": "给家里回了条消息，说已到家。", "polarity": "neutral", "ctx": "life"}
                ],
                "bedtime": [
                    {"tpl": "洗漱完躺下，脑子里还过了过明天的事。", "polarity": "neutral"},
                    {"tpl": "刷了会儿手机，眼皮慢慢沉下来。", "polarity": "neutral"},
                    {"tpl": "把明天要交的材料再确认一遍。", "polarity": "neutral"},
                    {"tpl": "想起白天一桩没办好的事，心里记挂着。", "polarity": "neg"},
                    {"tpl": "定好闹钟，关灯躺下。", "polarity": "neutral"}
                ],
                "off": [
                    {"stage": "commute", "t": "关掉电脑，顺着下班的人流往单位门口走，楼道安静下来。"},
                    {"stage": "commute", "t": "路边小店吃了碗热面，胃里暖过来。"},
                    {"stage": "commute", "t": "买了点菜，盘算晚上做点什么。"},
                    {"stage": "home", "t": "回到住处，把工牌和材料包挂好。"},
                    {"stage": "home", "t": "到家放下包，松了口气。"},
                    {"stage": "home", "t": "做饭或热了点剩菜，慢慢吃。"},
                    {"stage": "home", "t": "冲掉一天的疲惫，坐下缓了一会儿。"},
                    {"stage": "bed", "t": "给家里报了声平安，躺下揉了揉腰。"},
                    {"stage": "bed", "t": "洗完澡定好闹钟，把明天要带的材料备好。"}
                ]
            }
        },
        "mod": [
            {"tpl": "材料一次会签通过，省了来回修改。", "polarity": "pos", "cause": False, "mood": 4, "health": 1, "level": "scene"},
            {"tpl": "办事群众连声道谢，心里舒服一截。", "polarity": "pos", "cause": False, "mood": 5, "health": 0, "level": "scene"},
            {"tpl": "当天事项提前办结，节奏从容。", "polarity": "pos", "cause": False, "mood": 3, "health": 1, "level": "scene"},
            {"tpl": "同事帮着顶了一阵窗口，少跑一趟。", "polarity": "pos", "cause": False, "mood": 3, "health": 0, "level": "scene"},
            {"tpl": "报表核对顺利，一次交上去。", "polarity": "pos", "cause": False, "mood": 2, "health": 0, "level": "scene"},
            {"tpl": "群众对办理结果不满意，解释了半天。", "polarity": "neg", "cause": True, "mood": -5, "health": -1, "level": "scene"},
            {"tpl": "材料被退回修改，又得返工整理。", "polarity": "neg", "cause": True, "mood": -4, "health": -1, "level": "scene"},
            {"tpl": "报表数据对不上，翻记录核对了一阵。", "polarity": "neg", "cause": True, "mood": -3, "health": -1, "level": "scene"},
            {"tpl": "久坐一天，腰背和肩颈发僵。", "polarity": "neg", "cause": True, "mood": 0, "health": -3, "level": "scene"},
            {"tpl": "临时通知留下赶材料，计划被打乱。", "polarity": "neg", "cause": True, "mood": -3, "health": -1, "level": "scene"},
            {"tpl": "顺手整理了桌面上的卷宗和表格。", "polarity": "neutral", "cause": False, "mood": 0, "health": 0, "level": "scene"},
            {"tpl": "记了一笔当天办结的事项和待办。", "polarity": "neutral", "cause": False, "mood": 0, "health": 0, "level": "scene"},
            {"tpl": "和同事交换了一份材料的进度。", "polarity": "neutral", "cause": False, "mood": 0, "health": 0, "level": "scene"},
            {"tpl": "材料一处疏漏被指出，小额退回补正。", "polarity": "neg", "cause": True, "mood": -2, "health": 0, "income": -3, "level": "scene"}
        ],
        "decisions": [
            {"id": "g1", "type": "customer", "period": "noon", "time": "12:10",
             "cause": "一位群众对办理结果有情绪，在窗口语气不好，说材料卡得太死。",
             "options": [
                {"label": "先道歉把政策讲清", "result": "把条件和流程逐条说明，群众态度缓和下来。", "delta": {"mood": 2, "health": -1, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "help": 1}},
                {"label": "按规程不与争执", "result": "默默听完，把情绪压下，继续接下一桩。", "delta": {"mood": -4, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"alone": 1}},
                {"label": "请主管出面解释", "result": "记录情况请主管接待，由科室层面沟通。", "delta": {"mood": -2, "health": 0, "hours": 0, "income": -2, "units": 0}, "axis": {"talk": 1}}
             ]},
            {"id": "g2", "type": "coop", "period": "afternoon_low", "time": "15:00",
             "cause": "同事临时请假，手头一份材料和一阵窗口没人顶，请你帮忙协办。",
             "options": [
                {"label": "接下帮着协办", "result": "替他分担材料和窗口，对方记下人情，自己多忙一阵。", "delta": {"mood": 5, "health": -2, "hours": 0.5, "income": 0, "units": 1}, "axis": {"help": 1}},
                {"label": "婉拒先顾自己的", "result": "顾不上别人，先保住自己手上的材料进度。", "delta": {"mood": -1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"alone": 1}},
                {"label": "只挑熟悉的搭一手", "result": "挑自己熟悉的一项帮忙，其余让他自己安排。", "delta": {"mood": 2, "health": -1, "hours": 0.3, "income": 0, "units": 1}, "axis": {"run": 0.5, "help": 1}}
             ]},
            {"id": "g3", "type": "fault", "period": "evening_peak", "time": "18:20",
             "cause": "临近下班，报送材料里一处数据对不上，系统又有点卡顿。",
             "options": [
                {"label": "留下来核对修正", "result": "停下来把数据核准，耽误了下班时间。", "delta": {"mood": -2, "health": -2, "hours": 0.5, "income": 0, "units": 0}, "axis": {"rush": 1}},
                {"label": "找同事一起核对", "result": "请旁边同事帮忙对照记录，等人搭把手。", "delta": {"mood": -2, "health": -1, "hours": 0.3, "income": 0, "units": 0}, "axis": {"talk": 1, "help": 1}},
                {"label": "先归档明天再核", "result": "手头材料先收住，明天上班再复核数据。", "delta": {"mood": -3, "health": -2, "hours": 0, "income": 0, "units": 0}, "axis": {"alone": 1}}
             ]},
            {"id": "g4", "type": "health", "period": "forenoon", "time": "10:30",
             "cause": "一上午坐着填表，腰发酸、眼睛发涩，还撑得住，但状态往下掉。",
             "options": [
                {"label": "咬牙接着办公", "result": "带病坚持坐着，硬撑着赶材料，身体又掉一截。", "delta": {"mood": -2, "health": -6, "hours": 0, "income": 0, "units": 1}, "axis": {"alone": 1, "run": 1}},
                {"label": "起身走动歇会儿", "result": "站起来活动一下、接杯水，缓一阵再办公。", "delta": {"mood": 1, "health": 2, "hours": 0, "income": 0, "units": -1}, "axis": {"rest": 1}},
                {"label": "和科室说减点量", "result": "说明身体情况，先安排轻一点的手头事。", "delta": {"mood": 0, "health": 1, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "help": 1}}
             ]},
            {"id": "g5", "type": "family", "period": "morning_peak", "time": "08:40",
             "cause": "家里来电话，老人或孩子有点事，需要你回去一趟。",
             "options": [
                {"label": "先忙完上午再回", "result": "挂了电话继续办公，心里一直惦记着家里。", "delta": {"mood": -3, "health": -1, "hours": 0, "income": 0, "units": 0}, "axis": {"alone": 1, "run": 1}},
                {"label": "请家人先照看", "result": "电话里交代清楚，请家人先顶着，晚点再联系。", "delta": {"mood": -1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "help": 1}},
                {"label": "请假回去处理", "result": "当天提前离岗回家，少坐一段，进度也落下一截。", "delta": {"mood": 1, "health": 0, "hours": -2, "income": 0, "units": -2}, "axis": {"rest": 1, "help": 1}}
             ]},
            {"id": "g6", "type": "pressure", "period": "evening_peak", "time": "18:40",
             "cause": "领导在群里催一份汇总材料，盯着今天能不能交出来。",
             "options": [
                {"label": "留下来赶出来", "result": "加班把材料赶完，身体透支一截。", "delta": {"mood": -2, "health": -5, "hours": 2.0, "income": 0, "units": 2}, "axis": {"run": 1, "rush": 1}},
                {"label": "按自己节奏收尾", "result": "不被催着走，手上的事按顺序办完。", "delta": {"mood": 0, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "和领导说明进度", "result": "沟通今天材料的完成度，不硬扛着赶。", "delta": {"mood": 1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1}}
             ]},
            {"id": "g7", "type": "rule", "period": "noon", "time": "12:20",
             "cause": "熟人托你帮忙简化一道手续，想少走一道流程、早点办结。",
             "options": [
                {"label": "依规按流程办", "result": "按规定走完流程，慢几步，心里踏实。", "delta": {"mood": 1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "rest": 1}},
                {"label": "顺手帮着通融", "result": "省了几道手续，也冒了个风险，办了但人提心吊胆。", "delta": {"mood": -1, "health": -2, "hours": 0, "income": 2, "units": 0}, "axis": {"rush": 1, "alone": 1}},
                {"label": "看情况再决定", "result": "先答应看看材料，自己心里留着分寸。", "delta": {"mood": 0, "health": -1, "hours": 0, "income": 1, "units": 0}, "axis": {"alone": 1}}
             ]},
            {"id": "g8", "type": "leisure", "period": "afternoon_low", "time": "15:30",
             "cause": "下午一阵事务不多，这段时间可以自己安排。",
             "options": [
                {"label": "起身歇会儿透气", "result": "站一站、接杯水，身体缓过来一些。", "delta": {"mood": 4, "health": 3, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "顺手多理一份材料", "result": "提前整理一份待办材料，人也多忙一阵。", "delta": {"mood": -1, "health": -3, "hours": 0.6, "income": 0, "units": 1}, "axis": {"run": 1}},
                {"label": "把零散台账归整", "result": "把零散表格归整一遍，不多不少。", "delta": {"mood": 1, "health": -1, "hours": 0.8, "income": 0, "units": 1}, "axis": {"run": 0.5}}
             ]},
            {"id": "g9", "type": "overtime", "period": "evening_peak", "time": "19:10",
             "cause": "手上还有尾事，科室问要不要留下来加班，再赶一段。",
             "options": [
                {"label": "到点下班", "result": "按点走人，明天再收尾。", "delta": {"mood": 0, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "留下加班，记作调休", "result": "尾事赶完，这段工时记作调休、不另发现金，身体更累。", "delta": {"mood": -2, "health": -4, "hours": 2.0, "income": 0, "units": 2}, "axis": {"run": 1}},
                {"label": "留下加班，申请计发", "result": "尾事赶完，这段按加班计发（1.5 倍时薪），身体更累。", "delta": {"mood": -2, "health": -4, "hours": 2.0, "income": 0, "units": 2, "otPay": True}, "axis": {"run": 1}}
             ]},
            {"id": "g10", "type": "rest", "period": "noon", "time": "13:10",
             "cause": "午休难得缓口气，工位和茶水间都空着，这一阵你打算怎么歇？",
             "options": [
                {"label": "靠椅上眯一会儿", "result": "闭目养神，眼睛和腰松下来一截。", "delta": {"mood": 2, "health": 2, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "茶水间站着透透气", "result": "出去接杯水、走两步，肩颈活动开。", "delta": {"mood": 1, "health": 1, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "不歇，接着办公", "result": "赶着把材料清完，久坐又紧了一截。", "delta": {"mood": -1, "health": -2, "hours": 0, "income": 0, "units": 1}, "axis": {"run": 1, "alone": 1}}
             ]},
            {"id": "g11", "type": "leisure", "period": "night", "time": "21:30",
             "cause": "关上电脑离开单位，楼道已经安静，这一晚怎么安排？",
             "options": [
                {"label": "回家做饭早点休息", "result": "到家简单做点吃的，收拾完躺下，脑子松下来。", "delta": {"mood": 2, "health": 2, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "约朋友同事小聚", "result": "跟朋友出去吃了顿、聊了聊，心情舒展。", "delta": {"mood": 1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "help": 1}},
                {"label": "把没做完的事理理", "result": "回家又翻了翻没处理完的材料，心里记着待办。", "delta": {"mood": -1, "health": -1, "hours": 0, "income": 0, "units": 0}, "axis": {"run": 1}}
             ]}
        ]
    },
    # ==================== 8. 中小学教师（事业编·月薪·站立授课） ====================
    {
        "id": "school_teacher",
        "name": "中小学教师",
        "cat": "2-03",
        "pay": {"model": "salary", "unitName": "课时", "baseMonthly": 7800, "workDays": 21.75,
                "baseHours": 8.5, "baseUnits": 15, "baseIncome": 299},
        "persona": [
            {"role": "中小学教师 · 女 · 27 岁 · 县城", "sub": "本科 · 未婚 · 住校/租房 · 本地人",
             "tags": [["stat", "统计：性别/年龄/区域/学历/行业"], ["prob", "概率：婚姻/居住"], ["scene", "情景：课堂/学生/事件"]]},
            {"role": "中小学教师 · 男 · 38 岁 · 地市", "sub": "已婚 · 两个孩子 · 与家人同住 · 本科",
             "tags": [["stat", "统计：性别/年龄/区域/学历/行业"], ["prob", "概率：婚姻/子女"], ["scene", "情景：课堂/学生/事件"]]}
        ],
        "baseline": {
            "health": 70, "mood": 67, "hours": 8.5, "income": 359, "units": 15, "deliver": "授课 15 课时",
            "subHealth": "站立授课，嗓子和腿略累", "subMood": "和学生相处，有烦也有暖",
            "incomeSub": "日底薪约 ¥359（月薪按日折算）", "hoursSub": "在校时长含备课与批改", "deliverSub": "授课 15 课时",
            "ordersJ": "课时中位", "hoursJ": "略长于坐班", "incomeJ": "事业编制区间内", "deliverJ": "授课平稳",
            "conclude": "在校约 8.5 小时，课时处于中位；收入以固定基薪为主，当天备课、授课、批改连轴，节奏充实。",
            "eval": "一天在讲台、教室和办公室之间来回，学生、作业、家校沟通不断；收入靠编制内基薪，稳定但浮动不大。"
        },
        "profile": {
            "workForm": "站立授课", "coopDensity": "中", "coopForm": "同事备课与年级组配合", "lunch": "办公室桌椅上",
            "pressure": "学生状态与教学进度", "social": "学生、家长、同事", "bodyLoad": "站立授课"
        },
        "voices": {
            "help": {"name": "年级组里搭把手的人", "sentence": "同事忙不过来你替上一节课、帮着批一摞作业，大家互相补台。", "soul": "你替同事站的这几节课，哪天嗓子哑了谁替你上？", "line": "忙时你替同事代课、帮着批作业，{units} 课时里有一节是替年级组分的；办公室里的人情，换课时才记得。"},
            "talk": {"name": "先把话说通的人", "sentence": "学生有情绪、家长有疑问，你先把道理讲清楚，把对立换成沟通。", "soul": "这一堂课的顺，是耐心磨出来的，还是学生本来就省心？", "line": "学生有情绪、家长有疑问，你先把话说通，{units} 课时的沟通是你一句句聊出来的。"},
            "run": {"name": "赶着进度讲的人", "sentence": "你把进度压在课时和批改上，一节接一节往前推。", "soul": "赶出来的这些课，是教会了学生，还是只走完了进度？", "line": "今天站了 {hours} 小时、上了 {units} 课时，进度压在备课和批改上，一节接一节往前赶。"},
            "rest": {"name": "讲得住也歇得住的人", "sentence": "课间你肯回到办公室缓一缓，没把连轴转当成应该的。", "soul": "这片刻歇着，是偷个懒，还是嗓子在求你少说两句？", "line": "课间你肯回办公室缓一缓，{units} 课时没有硬扛满，状态还收得住。"},
            "neutral": {"name": "稳稳讲完一天的老师", "sentence": "按课表把今天的课上完，不急不躁。", "soul": "你在讲台上讲过的这些内容，几年后还有多少人记得？", "line": "按课表上完今天 {units} 课时，不急不躁，和学校里多数老师的一天差不多。"}
        },
        "events": {
            "pool": {
                "action": ["写板书", "批改作业", "备课时课件", "登记学生表现", "整理教具", "批阅测验卷"],
                "place": ["教室", "办公室", "走廊", "备课室", "操场边", "教研室"],
                "env": ["天有点凉", "刚下过雨", "教室窗边有风", "出着太阳", "天色擦黑", "楼里很静"],
                "body": ["嗓子发干", "腿有点酸", "精神尚可", "肩颈发紧", "脑子清楚"],
                "pos": ["学生主动举手回答", "作业交得整齐", "家长发来一句感谢", "课堂气氛活跃", "测验成绩不错", "同事帮着带了饭"],
                "neg": ["学生上课走神", "作业没收齐", "课堂纪律要维持", "测验有错漏", "站久了腿酸", "临时调课"]
            },
            "slots": {
                "wake": [
                    {"tpl": "早起洗漱，赶在早读前到学校。", "polarity": "neutral"},
                    {"tpl": "顺路买了份早点，边走边吃。", "polarity": "neutral"},
                    {"tpl": "{pos}", "polarity": "pos"},
                    {"tpl": "到办公室先{action}，翻了翻课表。", "polarity": "neutral"},
                    {"tpl": "手机弹出天气，{env}。", "polarity": "neutral"},
                    {"tpl": "昨晚备课文到挺晚，到办公室还发懵，先喝了口水。", "polarity": "neg", "delta": {"health": -2}}
                ],
                "morning_peak": [
                    {"tpl": "早读带学生齐读，检查了作业上交情况。", "polarity": "neutral"},
                    {"tpl": "第一节进教室，板书开讲。", "polarity": "neutral"},
                    {"tpl": "{place}，你{action}。", "polarity": "neutral"},
                    {"tpl": "同事过来对了下这周的教学进度。", "polarity": "neutral"},
                    {"tpl": "两个学生课间起了小争执，上前劝开。", "polarity": "neg"},
                    {"tpl": "{pos}", "polarity": "pos"}
                ],
                "forenoon": [
                    {"tpl": "讲完一个知识点，留了课堂练习。", "polarity": "neutral"},
                    {"tpl": "回到办公室批一摞作业。", "polarity": "neutral"},
                    {"tpl": "{place}，你{action}。", "polarity": "neutral"},
                    {"tpl": "核对今天要讲的课件，怕有疏漏。", "polarity": "neutral"},
                    {"tpl": "{pos}", "polarity": "pos"},
                    {"tpl": "作业错漏不少，得在课上再讲一遍。", "polarity": "neg"}
                ],
                "noon": [
                    {"tpl": "食堂吃饭，和邻桌同事聊了聊班里的事。", "polarity": "neutral"},
                    {"tpl": "回办公室歇了会儿，{body}。", "polarity": "neutral"},
                    {"tpl": "没顾上午休，又接了个家长电话。", "polarity": "neg"},
                    {"tpl": "{pos}", "polarity": "pos"},
                    {"tpl": "翻了翻手机，回了条家里消息。", "polarity": "neutral"},
                    {"tpl": "把上午没批完的作业先理齐。", "polarity": "neutral"}
                ],
                "afternoon_low": [
                    {"tpl": "按反馈备下午的课，调整了课件。", "polarity": "neutral"},
                    {"tpl": "接到年级组通知，记了下活动安排。", "polarity": "neutral"},
                    {"tpl": "{place}批改测验卷，{body}。", "polarity": "neutral"},
                    {"tpl": "同事请假，请你帮忙顶一节下午的课。", "polarity": "neutral"},
                    {"tpl": "{pos}", "polarity": "pos"},
                    {"tpl": "测验几处错漏，登记下来要讲评。", "polarity": "neg"}
                ],
                "evening_peak": [
                    {"tpl": "放学前汇总当天课堂情况，记在本子上。", "polarity": "neutral"},
                    {"tpl": "同事过来请教一份教案的写法。", "polarity": "neutral"},
                    {"tpl": "{pos}", "polarity": "pos"},
                    {"tpl": "年级组催问这一单元的进度。", "polarity": "neg"},
                    {"tpl": "放学铃响，又留下来交代了两句。", "polarity": "neutral"},
                    {"tpl": "把没批改的卷子先收好。", "polarity": "neutral"}
                ],
                "evening": [
                    {"tpl": "留下来把明天的课再备一版。", "polarity": "neutral"},
                    {"tpl": "办公室批改最后一摞作业。", "polarity": "neutral"},
                    {"tpl": "同事过来请教一份教案的写法。", "polarity": "neutral"},
                    {"tpl": "放学铃响，又留下来交代了两句。", "polarity": "neutral"},
                    {"tpl": "把没批改的卷子先收好。", "polarity": "neutral"},
                    {"tpl": "{env}，裹了裹外套。", "polarity": "neutral"}
                ],
                "night": [
                    {"tpl": "看了眼待办，把明天要备的课记下。", "polarity": "neutral"},
                    {"tpl": "讲了一天课，嗓子发干，喝了水。", "polarity": "neg", "delta": {"health": -2}},
                    {"tpl": "到家放下包，松了口气。", "polarity": "neutral", "ctx": "life"},
                    {"tpl": "做饭或热了点剩菜，慢慢吃。", "polarity": "neutral", "ctx": "life"},
                    {"tpl": "给家里回了条消息，说已到家。", "polarity": "neutral", "ctx": "life"}
                ],
                "bedtime": [
                    {"tpl": "洗漱完躺下，脑子里还过了过明天的课。", "polarity": "neutral"},
                    {"tpl": "刷了会儿手机，眼皮慢慢沉下来。", "polarity": "neutral"},
                    {"tpl": "把明天要带的教具再确认一遍。", "polarity": "neutral"},
                    {"tpl": "想起白天一个学生的情况，心里记挂着。", "polarity": "neg"},
                    {"tpl": "定好闹钟，关灯躺下。", "polarity": "neutral"}
                ],
                "off": [
                    {"stage": "commute", "t": "关掉电脑，顺着放学的人流往校门口走，校园慢慢安静下来。"},
                    {"stage": "commute", "t": "路边小店吃了碗热面，嗓子和胃都暖过来。"},
                    {"stage": "commute", "t": "买了点菜，盘算晚上做点什么。"},
                    {"stage": "home", "t": "回到住处，把教案和教具包挂好。"},
                    {"stage": "home", "t": "到家放下包，松了口气。"},
                    {"stage": "home", "t": "做饭或热了点剩菜，慢慢吃。"},
                    {"stage": "home", "t": "冲掉一天的疲惫，坐下缓了一会儿。"},
                    {"stage": "bed", "t": "给家里报了声平安，躺下揉了揉嗓子。"},
                    {"stage": "bed", "t": "洗完澡定好闹钟，把明天要备的课列好。"}
                ]
            }
        },
        "mod": [
            {"tpl": "课堂气氛活跃，学生抢着举手。", "polarity": "pos", "cause": False, "mood": 4, "health": 1, "level": "scene"},
            {"tpl": "家长发来一句感谢，心里舒服一截。", "polarity": "pos", "cause": False, "mood": 5, "health": 0, "level": "scene"},
            {"tpl": "当天课和作业提前收尾，节奏从容。", "polarity": "pos", "cause": False, "mood": 3, "health": 1, "level": "scene"},
            {"tpl": "同事帮着顶了一节课，少跑一趟。", "polarity": "pos", "cause": False, "mood": 3, "health": 0, "level": "scene"},
            {"tpl": "测验成绩不错，讲评顺利。", "polarity": "pos", "cause": False, "mood": 2, "health": 0, "level": "scene"},
            {"tpl": "学生上课走神，纪律要反复维持。", "polarity": "neg", "cause": True, "mood": -5, "health": -1, "level": "scene"},
            {"tpl": "作业错漏多，得再补讲一遍。", "polarity": "neg", "cause": True, "mood": -4, "health": -1, "level": "scene"},
            {"tpl": "家长电话沟通了半天，意见没对齐。", "polarity": "neg", "cause": True, "mood": -4, "health": -1, "level": "scene"},
            {"tpl": "站了一天课，嗓子和腿发僵。", "polarity": "neg", "cause": True, "mood": 0, "health": -3, "level": "scene"},
            {"tpl": "临时调课，备课计划被打乱。", "polarity": "neg", "cause": True, "mood": -3, "health": -1, "level": "scene"},
            {"tpl": "顺手整理了桌面上的作业本和教具。", "polarity": "neutral", "cause": False, "mood": 0, "health": 0, "level": "scene"},
            {"tpl": "记了一笔当天课时和待办。", "polarity": "neutral", "cause": False, "mood": 0, "health": 0, "level": "scene"},
            {"tpl": "和同事交换了一份教案的进度。", "polarity": "neutral", "cause": False, "mood": 0, "health": 0, "level": "scene"},
            {"tpl": "作业一处漏批被指出，退回补正。", "polarity": "neg", "cause": True, "mood": -2, "health": 0, "income": -3, "level": "scene"}
        ],
        "decisions": [
            {"id": "t1", "type": "customer", "period": "noon", "time": "12:10",
             "cause": "一位家长来沟通孩子的课堂表现，语气里带着不满意，觉得作业布置得偏多。",
             "options": [
                {"label": "先安抚把情况说清", "result": "把教学安排和作业考虑讲明白，家长态度缓和下来。", "delta": {"mood": 2, "health": -1, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "help": 1}},
                {"label": "按教学安排坚持", "result": "默默听完，按既定计划走，继续接下一桩。", "delta": {"mood": -4, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"alone": 1}},
                {"label": "请年级组长出面", "result": "记录情况请组长沟通，由年级层面协调。", "delta": {"mood": -2, "health": 0, "hours": 0, "income": -2, "units": 0}, "axis": {"talk": 1}}
             ]},
            {"id": "t2", "type": "coop", "period": "afternoon_low", "time": "15:00",
             "cause": "同事临时有事，请你帮忙顶一节下午的课、批一摞作业。",
             "options": [
                {"label": "接下帮着代课", "result": "替他上了一节课、批了作业，对方记了人情，自己多忙一阵。", "delta": {"mood": 5, "health": -2, "hours": 0.5, "income": 0, "units": 1}, "axis": {"help": 1}},
                {"label": "婉拒先顾自己的", "result": "顾不上别人，先保住自己班上的进度。", "delta": {"mood": -1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"alone": 1}},
                {"label": "只挑熟悉的搭一手", "result": "挑自己熟悉的一节帮忙，其余让他自己安排。", "delta": {"mood": 2, "health": -1, "hours": 0.3, "income": 0, "units": 1}, "axis": {"run": 0.5, "help": 1}}
             ]},
            {"id": "t3", "type": "fault", "period": "evening_peak", "time": "18:20",
             "cause": "放学前发现课件/教案一处错漏，手机投屏又不太顺。",
             "options": [
                {"label": "留下来改好", "result": "停下来把材料修正，耽误了下班时间。", "delta": {"mood": -2, "health": -2, "hours": 0.5, "income": 0, "units": 0}, "axis": {"rush": 1}},
                {"label": "找同事一起核对", "result": "请旁边同事帮忙对照教案，等人搭把手。", "delta": {"mood": -2, "health": -1, "hours": 0.3, "income": 0, "units": 0}, "axis": {"talk": 1, "help": 1}},
                {"label": "先收着明天再改", "result": "手头材料先收好，明天上课前再复核。", "delta": {"mood": -3, "health": -2, "hours": 0, "income": 0, "units": 0}, "axis": {"alone": 1}}
             ]},
            {"id": "t4", "type": "health", "period": "forenoon", "time": "10:30",
             "cause": "连着讲了几节课，嗓子发干、腿发酸，还撑得住，但状态往下掉。",
             "options": [
                {"label": "咬牙接着讲", "result": "带病坚持站着，硬撑着赶进度，身体又掉一截。", "delta": {"mood": -2, "health": -6, "hours": 0, "income": 0, "units": 1}, "axis": {"alone": 1, "run": 1}},
                {"label": "回办公室歇会儿", "result": "坐下喝口水、缓一阵，再接着上课。", "delta": {"mood": 1, "health": 2, "hours": 0, "income": 0, "units": -1}, "axis": {"rest": 1}},
                {"label": "和组里说减点量", "result": "说明身体情况，先安排轻一点的手头事。", "delta": {"mood": 0, "health": 1, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "help": 1}}
             ]},
            {"id": "t5", "type": "family", "period": "morning_peak", "time": "08:40",
             "cause": "家里来电话，老人或孩子有点事，需要你回去一趟。",
             "options": [
                {"label": "先上完上午课再回", "result": "挂了电话继续讲课，心里一直惦记着家里。", "delta": {"mood": -3, "health": -1, "hours": 0, "income": 0, "units": 0}, "axis": {"alone": 1, "run": 1}},
                {"label": "请家人先照看", "result": "电话里交代清楚，请家人先顶着，晚点再联系。", "delta": {"mood": -1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "help": 1}},
                {"label": "请假回去处理", "result": "当天提前离岗回家，少上一段，课程也落下一截。", "delta": {"mood": 1, "health": 0, "hours": -2, "income": 0, "units": -2}, "axis": {"rest": 1, "help": 1}}
             ]},
            {"id": "t6", "type": "pressure", "period": "evening_peak", "time": "18:40",
             "cause": "年级组在群里催这一单元的进度，盯着今天能不能往前赶。",
             "options": [
                {"label": "留下来赶进度", "result": "加班把课和作业赶完，身体透支一截。", "delta": {"mood": -2, "health": -5, "hours": 2.0, "income": 0, "units": 2}, "axis": {"run": 1, "rush": 1}},
                {"label": "按自己节奏收尾", "result": "不被催着走，手上的事按顺序办完。", "delta": {"mood": 0, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "和组长说明进度", "result": "沟通今天教学的完成度，不硬扛着赶。", "delta": {"mood": 1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1}}
             ]},
            {"id": "t7", "type": "rule", "period": "noon", "time": "12:20",
             "cause": "学生之间有个小违规，说情的想让你这次就睁一只眼过去。",
             "options": [
                {"label": "依规按规矩处理", "result": "按班级规矩走完，慢几步，心里踏实。", "delta": {"mood": 1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "rest": 1}},
                {"label": "这次就放过", "result": "省了一趟处理，也冒了个风险，放过但人心里不安。", "delta": {"mood": -1, "health": -2, "hours": 0, "income": 2, "units": 0}, "axis": {"rush": 1, "alone": 1}},
                {"label": "看认错态度再定", "result": "先听学生怎么说，自己心里留着分寸。", "delta": {"mood": 0, "health": -1, "hours": 0, "income": 1, "units": 0}, "axis": {"alone": 1}}
             ]},
            {"id": "t8", "type": "leisure", "period": "afternoon_low", "time": "15:30",
             "cause": "下午一阵事务不多，这段时间可以自己安排。",
             "options": [
                {"label": "起身歇会儿透气", "result": "站一站、接杯水，身体缓过来一些。", "delta": {"mood": 4, "health": 3, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "顺手多备一份课", "result": "提前备好一份待讲的课，人也多忙一阵。", "delta": {"mood": -1, "health": -3, "hours": 0.6, "income": 0, "units": 1}, "axis": {"run": 1}},
                {"label": "把零散作业归整", "result": "把零散作业本归整一遍，不多不少。", "delta": {"mood": 1, "health": -1, "hours": 0.8, "income": 0, "units": 1}, "axis": {"run": 0.5}}
             ]},
            {"id": "t9", "type": "overtime", "period": "evening_peak", "time": "19:10",
             "cause": "手上还有尾事，办公室问要不要留下来加班，再备一段课。",
             "options": [
                {"label": "到点下班", "result": "按点走人，明天再备课。", "delta": {"mood": 0, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "留下加班，记作调休", "result": "课件和作业赶完，这段工时记作调休、不另发现金，身体更累。", "delta": {"mood": -2, "health": -4, "hours": 2.0, "income": 0, "units": 2}, "axis": {"run": 1}},
                {"label": "留下加班，申请计发", "result": "课件和作业赶完，这段按加班计发（1.5 倍时薪），身体更累。", "delta": {"mood": -2, "health": -4, "hours": 2.0, "income": 0, "units": 2, "otPay": True}, "axis": {"run": 1}}
             ]},
            {"id": "t10", "type": "rest", "period": "noon", "time": "13:10",
             "cause": "午休难得缓口气，办公室和茶水间都空着，这一阵你打算怎么歇？",
             "options": [
                {"label": "靠椅上眯一会儿", "result": "闭目养神，嗓子和腰松下来一截。", "delta": {"mood": 2, "health": 2, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "茶水间站着透透气", "result": "出去接杯水、走两步，肩颈活动开。", "delta": {"mood": 1, "health": 1, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "不歇，接着备课", "result": "赶着把课备完，久坐又紧了一截。", "delta": {"mood": -1, "health": -2, "hours": 0, "income": 0, "units": 1}, "axis": {"run": 1, "alone": 1}}
             ]},
            {"id": "t11", "type": "leisure", "period": "night", "time": "21:30",
             "cause": "离开学校回到住处，天已经黑透，这一晚怎么安排？",
             "options": [
                {"label": "做饭早点休息", "result": "到家简单做点吃的，收拾完躺下，脑子松下来。", "delta": {"mood": 2, "health": 2, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "约朋友同事小聚", "result": "跟朋友出去吃了顿、聊了聊，心情舒展。", "delta": {"mood": 1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "help": 1}},
                {"label": "把没备完的课理理", "result": "回家又翻了翻教案，心里记着明天的待办。", "delta": {"mood": -1, "health": -1, "hours": 0, "income": 0, "units": 0}, "axis": {"run": 1}}
             ]}
        ]
    },
    # ==================== 9. 软件工程师（企业研发·月薪·加班偏多） ====================
    {
        "id": "software_engineer",
        "name": "软件工程师",
        "cat": "2-04",
        "pay": {"model": "salary", "unitName": "模块", "baseMonthly": 30000, "workDays": 21.75,
                "overtimePay": 1000, "baseHours": 10.0, "baseUnits": 3, "baseIncome": 1379},
        "persona": [
            {"role": "软件工程师 · 男 · 30 岁 · 一线", "sub": "本科/硕士 · 未婚 · 租房 · 互联网/科技",
             "tags": [["stat", "统计：性别/年龄/区域/学历/行业"], ["prob", "概率：婚姻/居住"], ["scene", "情景：需求/联调/事件"]]},
            {"role": "软件工程师 · 女 · 33 岁 · 一线", "sub": "已婚 · 一个学龄前子女 · 与家人同住 · 硕士",
             "tags": [["stat", "统计：性别/年龄/区域/学历/行业"], ["prob", "概率：婚姻/子女"], ["scene", "情景：需求/联调/事件"]]}
        ],
        "baseline": {
            "health": 68, "mood": 65, "hours": 10.0, "income": 1379, "units": 3, "deliver": "推进模块 3 个",
            "subHealth": "久坐对屏，颈椎和眼睛偏累", "subMood": "解决问题有成就感，需求变更也烦",
            "incomeSub": "日底薪约 ¥1379（月薪按日折算）+ 加班", "hoursSub": "在岗时长含评审与联调", "deliverSub": "推进模块 3 个",
            "ordersJ": "模块中位", "hoursJ": "长于标准坐班", "incomeJ": "技术岗高位区间", "deliverJ": "推进平稳",
            "conclude": "在岗约 10 小时，推进模块处于中位；收入以较高基薪为主，当天需求、编码、联调连轴，加班偏多。",
            "eval": "一天大半在工位和评审之间，需求变更、代码、联调不断；收入在技术岗里偏上，靠长工时和项目成果换取。"
        },
        "profile": {
            "workForm": "工位研发", "coopDensity": "中", "coopForm": "评审联调与跨组配合", "lunch": "工位靠椅上",
            "pressure": "需求变更与线上问题", "social": "产品、测试、同事", "bodyLoad": "久坐对屏",
            "schedule": "late"
        },
        "voices": {
            "help": {"name": "跨组搭把手的人", "sentence": "同事卡在问题上你帮忙评审、联调一把，大家互相补台。", "soul": "你替同事查的这个 bug，哪天线上炸了谁来陪你一起守？", "line": "卡住时你帮同事评审、联调一把，{units} 个模块里有一块是帮团队分担的；评审桌上的人情，出问题时才记得。"},
            "talk": {"name": "先把需求对齐的人", "sentence": "产品和测试有分歧，你先把口径和边界讲清楚，把对立换成对齐。", "soul": "这一版的顺，是沟通磨出来的，还是需求本来就清楚？", "line": "产品和测试有分歧，你先把口径讲清楚，{units} 个模块的对齐是你一句句沟通出来的。"},
            "run": {"name": "赶着版本走的人", "sentence": "你把进度压在排期和联调上，一版接一版往前推。", "soul": "赶出来的这些模块，是真交付了价值，还是只赶在了 deadline 前？", "line": "今天对屏 {hours} 小时、推进 {units} 个模块，进度压在排期和联调上，一版接一版往前赶。"},
            "rest": {"name": "写得住也歇得住的人", "sentence": "间隙你肯离开工位缓一缓，没把连轴转当成标配。", "soul": "这片刻歇着，是摸鱼，还是颈椎在求你别再硬顶？", "line": "间隙你肯离开工位缓一缓，{units} 个模块没有硬扛满，状态还收得住。"},
            "neutral": {"name": "稳稳推完一天的工程师", "sentence": "按排期把今天的模块推进完，不急不躁。", "soul": "你写下的这些代码，几个版本之后还有多少人读得懂？", "line": "按排期推完今天 {units} 个模块，不急不躁，和团队里多数工程师的一天差不多。"}
        },
        "events": {
            "pool": {
                "action": ["写功能代码", "联调接口", "评审改动", "排查报错", "整理测试用例", "更新技术文档"],
                "place": ["工位", "评审会议室", "联调区", "走廊", "茶水间", "代码仓库"],
                "env": ["空调偏凉", "办公室灯一直亮着", "窗外天擦黑", "出着太阳", "楼里人不多", "工位比较挤"],
                "body": ["颈椎发僵", "眼睛发干", "精神尚可", "肩膀发酸", "脑子清楚"],
                "pos": ["评审一次通过", "bug 顺利定位", "接口联调顺畅", "同事帮着看了段代码", "需求对齐顺利", "提前合入代码"],
                "neg": ["测试提来新 bug", "构建反复报错", "需求临时变更", "联调接口对不上", "久坐脖子发硬", "临时通知加班"]
            },
            "slots": {
                "wake": [
                    {"tpl": "早起赶通勤，到工位先开电脑。", "polarity": "neutral"},
                    {"tpl": "楼下买了杯咖啡，边走边看消息。", "polarity": "neutral"},
                    {"tpl": "{pos}", "polarity": "pos"},
                    {"tpl": "到工位先{action}，扫了眼待办和告警。", "polarity": "neutral"},
                    {"tpl": "手机弹出天气，{env}。", "polarity": "neutral"},
                    {"tpl": "昨晚改代码到挺晚，坐下还发懵，先灌了口水。", "polarity": "neg", "delta": {"health": -2}},
                    {"tpl": "前夜收工太晚，闹钟响了两遍才起来，脑袋发沉。", "polarity": "neg", "delta": {"health": -1}}
                ],
                "morning_peak": [
                    {"tpl": "站会同步昨天进度和今天计划，领了模块。", "polarity": "neutral"},
                    {"tpl": "产品过来对这一版的需求边界。", "polarity": "neutral"},
                    {"tpl": "{place}，你{action}。", "polarity": "neutral"},
                    {"tpl": "同事请帮忙评审一段改动。", "polarity": "neutral"},
                    {"tpl": "线上告警闪了一下，先看了眼日志。", "polarity": "neg"},
                    {"tpl": "{pos}", "polarity": "pos"}
                ],
                "forenoon": [
                    {"tpl": "写完一个功能分支，跑了下测试。", "polarity": "neutral"},
                    {"tpl": "回工位处理测试提来的问题。", "polarity": "neutral"},
                    {"tpl": "{place}，你{action}。", "polarity": "neutral"},
                    {"tpl": "联调前又核对了一遍接口字段，怕对不上。", "polarity": "neutral"},
                    {"tpl": "{pos}", "polarity": "pos"},
                    {"tpl": "构建反复报错，得翻日志排查。", "polarity": "neg"}
                ],
                "noon": [
                    {"tpl": "食堂吃饭，和邻桌同事聊了聊技术方案。", "polarity": "neutral"},
                    {"tpl": "回工位歇了会儿，{body}。", "polarity": "neutral"},
                    {"tpl": "没顾上午休，又被叫去对了个需求。", "polarity": "neg"},
                    {"tpl": "{pos}", "polarity": "pos"},
                    {"tpl": "翻了翻手机，回了条家里消息。", "polarity": "neutral"},
                    {"tpl": "把上午没合入的改动先理齐。", "polarity": "neutral"}
                ],
                "afternoon_low": [
                    {"tpl": "按反馈调整模块，改了一版代码。", "polarity": "neutral"},
                    {"tpl": "接到联调通知，记了下对接的人。", "polarity": "neutral"},
                    {"tpl": "{place}排查问题，{body}。", "polarity": "neutral"},
                    {"tpl": "同事卡住，拉你帮忙一起看段代码。", "polarity": "neutral"},
                    {"tpl": "{pos}", "polarity": "pos"},
                    {"tpl": "需求临时改了口径，代码要跟着调。", "polarity": "neg"}
                ],
                "evening_peak": [
                    {"tpl": "下班前汇总当天提交情况，更新看板。", "polarity": "neutral"},
                    {"tpl": "同事过来请教一段实现思路。", "polarity": "neutral"},
                    {"tpl": "{pos}", "polarity": "pos"},
                    {"tpl": "产品催问这一版的联调进度。", "polarity": "neg"},
                    {"tpl": "临近下班，测试又提来一个 bug。", "polarity": "neutral"},
                    {"tpl": "把没提交的改动先收好。", "polarity": "neutral"}
                ],
                "evening": [
                    {"tpl": "留下来把这一版改动再提一版。", "polarity": "neutral"},
                    {"tpl": "对着屏幕把联调问题再查一遍。", "polarity": "neutral"},
                    {"tpl": "同事过来请教一段实现思路。", "polarity": "neutral"},
                    {"tpl": "临近下班，测试又提来一个 bug。", "polarity": "neutral"},
                    {"tpl": "把没提交的改动先收好。", "polarity": "neutral"},
                    {"tpl": "{env}，裹了裹外套。", "polarity": "neutral"}
                ],
                "night": [
                    {"tpl": "看了眼待办，把明天要改的模块记下。", "polarity": "neutral"},
                    {"tpl": "对屏一天，颈椎发僵，活动了下。", "polarity": "neg", "delta": {"health": -2}},
                    {"tpl": "到家放下包，松了口气。", "polarity": "neutral", "ctx": "life"},
                    {"tpl": "做饭或点了份外卖，慢慢吃。", "polarity": "neutral", "ctx": "life"},
                    {"tpl": "给家里回了条消息，说已到家。", "polarity": "neutral", "ctx": "life"}
                ],
                "bedtime": [
                    {"tpl": "洗漱完躺下，脑子里还过了过明天的改动。", "polarity": "neutral"},
                    {"tpl": "刷了会儿技术帖，眼皮慢慢沉下来。", "polarity": "neutral"},
                    {"tpl": "把明天要提的代码再确认一遍。", "polarity": "neutral"},
                    {"tpl": "想起白天一个没定位的问题，心里记挂着。", "polarity": "neg"},
                    {"tpl": "定好闹钟，关灯躺下。", "polarity": "neutral"}
                ],
                "late_night": [
                    {"tpl": "办公室只剩几盏灯，你对着屏幕把联调问题再过一遍。", "polarity": "neutral"},
                    {"tpl": "群里还在对接口字段，你逐条回了消息。", "polarity": "neutral"},
                    {"tpl": "{place}，你{action}。", "polarity": "neutral"},
                    {"tpl": "揉揉发胀的眼睛，把这一版改动提交上去。", "polarity": "neg", "delta": {"health": -1}},
                    {"tpl": "线上告警又闪了一下，先翻了眼日志。", "polarity": "neg"},
                    {"tpl": "这段逻辑终于跑通，松了口气。", "polarity": "pos"}
                ],
                "late_dawn": [
                    {"tpl": "看了眼时间已经过了零点，把剩下的改动收好。", "polarity": "neutral"},
                    {"tpl": "凌晨的楼里很静，合上电脑前又核对了一遍提交。", "polarity": "neutral"},
                    {"tpl": "把明天要接着改的模块记在待办里。", "polarity": "neutral"},
                    {"tpl": "脖子和肩膀发僵，起身活动了两下。", "polarity": "neg", "delta": {"health": -1}},
                    {"tpl": "最后跑了一遍测试，确认没把问题带上。", "polarity": "pos"},
                    {"tpl": "困意一阵阵上来，全靠这杯咖啡撑着。", "polarity": "neg"}
                ],
                "off": [
                    {"stage": "commute", "t": "合上电脑，顺着下班的人流往写字楼外走，办公室灯慢慢熄了。"},
                    {"stage": "commute", "t": "路边小店吃了碗热面，胃里暖过来。"},
                    {"stage": "commute", "t": "买了点吃的，盘算晚上做点什么。"},
                    {"stage": "home", "t": "回到住处，把电脑包和工牌挂好。"},
                    {"stage": "home", "t": "到家放下包，松了口气。"},
                    {"stage": "home", "t": "做饭或点了份外卖，慢慢吃。"},
                    {"stage": "home", "t": "冲掉一天的疲惫，坐下缓了一会儿。"},
                    {"stage": "bed", "t": "给家里报了声平安，躺下揉了揉脖子。"},
                    {"stage": "bed", "t": "洗完澡定好闹钟，把明天要改的模块列好。"}
                ]
            }
        },
        "mod": [
            {"tpl": "评审一次通过，省了来回改。", "polarity": "pos", "cause": False, "mood": 4, "health": 1, "level": "scene"},
            {"tpl": "bug 顺利定位，心里舒服一截。", "polarity": "pos", "cause": False, "mood": 5, "health": 0, "level": "scene"},
            {"tpl": "当天模块提前合入，节奏从容。", "polarity": "pos", "cause": False, "mood": 3, "health": 1, "level": "scene"},
            {"tpl": "同事帮着看了段代码，少绕一趟。", "polarity": "pos", "cause": False, "mood": 3, "health": 0, "level": "scene"},
            {"tpl": "接口联调顺畅，一次对上。", "polarity": "pos", "cause": False, "mood": 2, "health": 0, "level": "scene"},
            {"tpl": "测试提来新 bug，得再排查。", "polarity": "neg", "cause": True, "mood": -5, "health": -1, "level": "scene"},
            {"tpl": "构建反复报错，翻日志折腾一阵。", "polarity": "neg", "cause": True, "mood": -4, "health": -1, "level": "scene"},
            {"tpl": "需求临时变更，代码要跟着调。", "polarity": "neg", "cause": True, "mood": -4, "health": -1, "level": "scene"},
            {"tpl": "久坐一天，颈椎和眼睛发僵。", "polarity": "neg", "cause": True, "mood": 0, "health": -3, "level": "scene"},
            {"tpl": "临时通知留下赶版本，计划被打乱。", "polarity": "neg", "cause": True, "mood": -3, "health": -1, "level": "scene"},
            {"tpl": "顺手整理了桌面上的分支和文档。", "polarity": "neutral", "cause": False, "mood": 0, "health": 0, "level": "scene"},
            {"tpl": "记了一笔当天提交和待办。", "polarity": "neutral", "cause": False, "mood": 0, "health": 0, "level": "scene"},
            {"tpl": "和同事交换了一份模块的进度。", "polarity": "neutral", "cause": False, "mood": 0, "health": 0, "level": "scene"},
            {"tpl": "一处边界漏判被测出，退回补修。", "polarity": "neg", "cause": True, "mood": -2, "health": 0, "income": -3, "level": "scene"}
        ],
        "decisions": [
            {"id": "e1", "type": "task_conflict", "period": "noon", "time": "11:52",
             "cause": "两个功能都在排期上，人手和时间只能先推一个，你怎么取舍？",
             "options": [
                {"label": "先做排期更紧的", "result": "先保 deadline 紧的一块，另一块延后。", "delta": {"mood": -4, "health": -2, "hours": 0, "income": 0, "units": 0}, "axis": {"rush": 1, "alone": 1}},
                {"label": "两个都接着推", "result": "两头兼顾，进度都慢一截，自己也更累。", "delta": {"mood": -8, "health": -5, "hours": 0, "income": 0, "units": 0}, "axis": {"alone": 1}},
                {"label": "拉产品重新对齐优先级", "result": "沟通两块需求的先后，按优先级排开发顺序。", "delta": {"mood": -2, "health": -1, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "help": 1}}
             ]},
            {"id": "e2", "type": "coop", "period": "afternoon_low", "time": "15:00",
             "cause": "同事卡在一个问题上，请你帮忙评审一段改动、一起联调。",
             "options": [
                {"label": "接下帮着评审联调", "result": "替他查了问题、对了接口，对方记了人情，自己多忙一阵。", "delta": {"mood": 5, "health": -2, "hours": 0.5, "income": 0, "units": 1}, "axis": {"help": 1}},
                {"label": "婉拒先顾自己的", "result": "顾不上别人，先保住自己手上的模块。", "delta": {"mood": -1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"alone": 1}},
                {"label": "只挑熟悉的看一眼", "result": "挑自己熟悉的一段帮忙看，其余让他自己安排。", "delta": {"mood": 2, "health": -1, "hours": 0.3, "income": 0, "units": 1}, "axis": {"run": 0.5, "help": 1}}
             ]},
            {"id": "e3", "type": "fault", "period": "evening_peak", "time": "18:20",
             "cause": "临近下班，线上/构建冒出一个报错，日志还不太好定位。",
             "options": [
                {"label": "留下来排查修好", "result": "停下来把问题定位，耽误了下班时间。", "delta": {"mood": -2, "health": -2, "hours": 0.5, "income": 0, "units": 0}, "axis": {"rush": 1}},
                {"label": "拉同事一起定位", "result": "请旁边同事帮忙对照日志，等人搭把手。", "delta": {"mood": -2, "health": -1, "hours": 0.3, "income": 0, "units": 0}, "axis": {"talk": 1, "help": 1}},
                {"label": "先收着明天再查", "result": "手头问题先记下，明天上班再复核排查。", "delta": {"mood": -3, "health": -2, "hours": 0, "income": 0, "units": 0}, "axis": {"alone": 1}}
             ]},
            {"id": "e4", "type": "health", "period": "forenoon", "time": "10:30",
             "cause": "一上午盯着屏幕，颈椎发僵、眼睛发干，还撑得住，但状态往下掉。",
             "options": [
                {"label": "咬牙接着写", "result": "带病坚持对屏，硬撑着赶版本，身体又掉一截。", "delta": {"mood": -2, "health": -6, "hours": 0, "income": 0, "units": 1}, "axis": {"alone": 1, "run": 1}},
                {"label": "起身走动歇会儿", "result": "站起来活动一下、接杯水，缓一阵再写代码。", "delta": {"mood": 1, "health": 2, "hours": 0, "income": 0, "units": -1}, "axis": {"rest": 1}},
                {"label": "和组里说减点量", "result": "说明身体情况，先安排轻一点的手头事。", "delta": {"mood": 0, "health": 1, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "help": 1}}
             ]},
            {"id": "e5", "type": "family", "period": "morning_peak", "time": "08:40",
             "cause": "家里来电话，老人或孩子有点事，需要你回去一趟。",
             "options": [
                {"label": "先忙完上午再回", "result": "挂了电话继续写代码，心里一直惦记着家里。", "delta": {"mood": -3, "health": -1, "hours": 0, "income": 0, "units": 0}, "axis": {"alone": 1, "run": 1}},
                {"label": "请家人先照看", "result": "电话里交代清楚，请家人先顶着，晚点再联系。", "delta": {"mood": -1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "help": 1}},
                {"label": "请假回去处理", "result": "当天提前离岗回家，少写一段，进度也落下一截。", "delta": {"mood": 1, "health": 0, "hours": -2, "income": 0, "units": -2}, "axis": {"rest": 1, "help": 1}}
             ]},
            {"id": "e6", "type": "pressure", "period": "evening_peak", "time": "18:40",
             "cause": "产品在群里催这一版的联调进度，盯着今天能不能往前推。",
             "options": [
                {"label": "留下来赶版本", "result": "加班把模块和联调赶完，身体透支一截。", "delta": {"mood": -2, "health": -5, "hours": 2.0, "income": 0, "units": 2}, "axis": {"run": 1, "rush": 1}},
                {"label": "按自己节奏收尾", "result": "不被催着走，手上的事按顺序办完。", "delta": {"mood": 0, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "和产品说明进度", "result": "沟通今天版本的完成度，不硬扛着赶。", "delta": {"mood": 1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1}}
             ]},
            {"id": "e7", "type": "rule", "period": "noon", "time": "12:20",
             "cause": "为赶进度，一段代码可以绕开规范先凑上去，或复制一段现成逻辑顶用。",
             "options": [
                {"label": "按规范写稳妥", "result": "按规范写完整，慢几步，心里踏实。", "delta": {"mood": 1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "rest": 1}},
                {"label": "先凑上去赶进度", "result": "省了点时间，也冒了个隐患，功能跑通但技术债留下。", "delta": {"mood": -1, "health": -2, "hours": 0, "income": 2, "units": 0}, "axis": {"rush": 1, "alone": 1}},
                {"label": "看风险再决定", "result": "先判断这段逻辑的影响面，自己心里留着分寸。", "delta": {"mood": 0, "health": -1, "hours": 0, "income": 1, "units": 0}, "axis": {"alone": 1}}
             ]},
            {"id": "e8", "type": "leisure", "period": "afternoon_low", "time": "15:30",
             "cause": "下午一阵阻塞不多，这段时间可以自己安排。",
             "options": [
                {"label": "起身歇会儿透气", "result": "站一站、接杯水，身体缓过来一些。", "delta": {"mood": 4, "health": 3, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "顺手多推一块模块", "result": "提前推进一块待办模块，人也多忙一阵。", "delta": {"mood": -1, "health": -3, "hours": 0.6, "income": 0, "units": 1}, "axis": {"run": 1}},
                {"label": "把零散改动归整", "result": "把零散提交归整一遍，不多不少。", "delta": {"mood": 1, "health": -1, "hours": 0.8, "income": 0, "units": 1}, "axis": {"run": 0.5}}
             ]},
            {"id": "e9", "type": "overtime", "period": "evening_peak", "time": "19:10",
             "cause": "手上还有尾事，团队问要不要留下来加班，再赶一段版本。",
             "options": [
                {"label": "到点下班", "result": "按点走人，明天再收尾。", "delta": {"mood": 0, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "加两小时班", "result": "把尾事和联调赶完，身体更累。", "delta": {"mood": -2, "health": -4, "hours": 2.0, "income": 0, "units": 2}, "axis": {"run": 1}},
                {"label": "帮同事分担一块改动", "result": "接手同事一块代码收尾，对方记了人情，自己多忙一阵。", "delta": {"mood": 5, "health": -1, "hours": 0.5, "income": 0, "units": 1}, "axis": {"help": 1}}
             ]},
            {"id": "e10", "type": "rest", "period": "noon", "time": "13:10",
             "cause": "午休难得缓口气，工位和茶水间都空着，这一阵你打算怎么歇？",
             "options": [
                {"label": "靠椅上眯一会儿", "result": "闭目养神，颈椎和腰松下来一截。", "delta": {"mood": 2, "health": 2, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "茶水间站着透透气", "result": "出去接杯水、走两步，肩颈活动开。", "delta": {"mood": 1, "health": 1, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "不歇，接着写代码", "result": "不敢停，继续推版本，身体又紧了一截。", "delta": {"mood": -1, "health": -2, "hours": 0, "income": 0, "units": 1}, "axis": {"run": 1, "alone": 1}}
             ]},
            {"id": "e11", "type": "leisure", "period": "night", "time": "21:30",
             "cause": "离开公司回到住处，天已经黑透，这一晚怎么安排？",
             "options": [
                {"label": "做饭早点休息", "result": "到家简单做点吃的，收拾完躺下，脑子松下来。", "delta": {"mood": 2, "health": 2, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "约同事朋友小聚", "result": "跟朋友出去吃了顿、聊了聊，心情舒展。", "delta": {"mood": 1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "help": 1}},
                {"label": "把没改完的代码理理", "result": "回家又翻了翻待办分支，心里记着明天的进度。", "delta": {"mood": -1, "health": -1, "hours": 0, "income": 0, "units": 0}, "axis": {"run": 1}}
             ]}
        ]
    },
    # ==================== 10. 自雇小吃店主（自营·抽成口径·自负盈亏） ====================
    {
        "id": "self_employed_owner",
        "name": "小吃店主",
        "cat": "3-02",
        "pay": {"model": "commission", "unitName": "份", "gross": 600, "commissionRate": 0.35,
                "rental": 180, "energy": 40, "baseUnits": 90, "baseHours": 10.0, "baseIncome": 170},
        "persona": [
            {"role": "小吃店主 · 男 · 36 岁 · 县城", "sub": "自雇 · 已婚 · 两个孩子 · 与家人同住 · 初中/高中",
             "tags": [["stat", "统计：性别/年龄/区域/城乡/教育/行业"], ["prob", "概率：婚姻/子女/家庭"], ["scene", "情景：客流/备货/事件"]]},
            {"role": "小吃店主 · 女 · 42 岁 · 乡镇", "sub": "自雇 · 已婚 · 一个孩子 · 租房 · 初中",
             "tags": [["stat", "统计：性别/年龄/区域/城乡/教育"], ["prob", "概率：婚姻/子女"], ["scene", "情景：客流/备货/事件"]]}
        ],
        "baseline": {
            "health": 66, "mood": 63, "hours": 10.0, "income": 170, "units": 90, "deliver": "售出 90 份",
            "subHealth": "久站备餐，腰腿和油烟熏得累", "subMood": "自己当老板，忙闲都自己担",
            "incomeSub": "流水扣食材/租金/水电后约 ¥170", "hoursSub": "看店时长含备货与收摊", "deliverSub": "售出 90 份",
            "ordersJ": "份数中位", "hoursJ": "长于坐班", "incomeJ": "自营浮动区间", "deliverJ": "经营平稳",
            "conclude": "看店约 10 小时，售出份数处于中位；收入要扣掉食材、租金和能耗，当天客流平稳，盈亏都自己担。",
            "eval": "一天从备货守到收摊，客流、损耗、账上流水都靠自己盯；没有固定上下班，赚多赚少全看当天经营。"
        },
        "profile": {
            "workForm": "自营看店", "coopDensity": "低", "coopForm": "独自操持/帮工搭手", "lunch": "柜台后折叠床上",
            "pressure": "客流备货与损耗", "social": "顾客、供货商", "bodyLoad": "站立备餐"
        },
        "voices": {
            "help": {"name": "邻里间搭把手的人", "sentence": "街坊忙不过来你搭个手、帮衬一下，大家互相照应。", "soul": "你给街坊让的这一口，哪天店里忙乱谁来帮你看一眼？", "line": "邻里忙时你搭个手、帮衬一下，{units} 份里有几单是照应街坊的；街坊人情，生意冷清时才记得。"},
            "talk": {"name": "先把招呼打热的人", "sentence": "顾客有意见，你先把出品和账讲明白，把争执换成买卖。", "soul": "这一单的回头客，是客气换来的，还是味道本来就留得住人？", "line": "顾客有意见，你先把话说开，{units} 份的买卖是你一句句招呼留下来的。"},
            "run": {"name": "围着灶台转的人", "sentence": "你把心思压在备货和客流上，一份接一份往前赶。", "soul": "赶出来的这些份，是真挣到了钱，还是只挣回了辛苦？", "line": "今天站了 {hours} 小时、卖出 {units} 份，心思压在备货和客流上，一份接一份往前赶。"},
            "rest": {"name": "守得住也歇得住的人", "sentence": "闲时你肯坐下来喘口气，没把全天连轴当成应该的。", "soul": "这片刻坐着，是偷懒，还是腰腿在求你别再站？", "line": "闲时你肯坐下喘口气，{units} 份没有硬扛满，状态还收得住。"},
            "neutral": {"name": "稳稳守完一天的店主", "sentence": "按客流把今天的生意做完，不疾不徐。", "soul": "你招呼过的这些客人，有多少还会走回这条街？", "line": "按客流做完今天 {units} 份，不疾不徐，和街上多数小店主的一天差不多。"}
        },
        "events": {
            "pool": {
                "action": ["择菜备料", "和面调馅", "擦拭灶台", "称重装袋", "招呼进店客人", "清点当日流水"],
                "place": ["后厨", "店门口", "操作台", "调料架", "摊位边", "收银台"],
                "env": ["天有点凉", "刚下过雨", "灶台边很热", "出着太阳", "天色擦黑", "街上人不多"],
                "body": ["腰腿发酸", "精神尚可", "被油烟熏得咳", "手腕发酸", "脑子清楚"],
                "pos": ["老顾客进门打招呼", "一锅卖得快", "顾客夸分量足", "街坊帮着搭了把手", "补货送得及时", "账上流水不错"],
                "neg": ["客流稀冷清", "食材不够新鲜", "找零差点出错", "剩货压在手里", "久站腰腿酸", "设备出点小毛病"]
            },
            "slots": {
                "wake": [
                    {"tpl": "天没亮就起身，赶去店里备料。", "polarity": "neutral"},
                    {"tpl": "路上买了点早点，垫一口再忙活。", "polarity": "neutral"},
                    {"tpl": "{pos}", "polarity": "pos"},
                    {"tpl": "到店先{action}，盘了盘昨天的存货。", "polarity": "neutral"},
                    {"tpl": "手机弹出天气，{env}。", "polarity": "neutral"},
                    {"tpl": "起得太早，头还有点发懵，先灌了口热水。", "polarity": "neg", "delta": {"health": -2}}
                ],
                "morning_peak": [
                    {"tpl": "早高峰客人陆续进来，招呼着下单。", "polarity": "neutral"},
                    {"tpl": "后厨备料、出餐连着转。", "polarity": "neutral"},
                    {"tpl": "{place}，你{action}。", "polarity": "neutral"},
                    {"tpl": "供货商送到货，点了点数量。", "polarity": "neutral"},
                    {"tpl": "两单撞在一起，手脚得加快。", "polarity": "neg"},
                    {"tpl": "{pos}", "polarity": "pos"}
                ],
                "forenoon": [
                    {"tpl": "给一桌客人出完餐，收拾了台面。", "polarity": "neutral"},
                    {"tpl": "回操作台备下一拨料。", "polarity": "neutral"},
                    {"tpl": "{place}，你{action}。", "polarity": "neutral"},
                    {"tpl": "核对流水和找零，怕对不上。", "polarity": "neutral"},
                    {"tpl": "{pos}", "polarity": "pos"},
                    {"tpl": "备的料差点不够，得赶紧补。", "polarity": "neg"}
                ],
                "noon": [
                    {"tpl": "午高峰忙完，自己扒了两口饭。", "polarity": "neutral"},
                    {"tpl": "坐下歇了会儿，{body}。", "polarity": "neutral"},
                    {"tpl": "没顾上歇，又进来一拨客人。", "polarity": "neg"},
                    {"tpl": "{pos}", "polarity": "pos"},
                    {"tpl": "翻了翻手机，回了条家里消息。", "polarity": "neutral"},
                    {"tpl": "把上午剩的料先归整好。", "polarity": "neutral"}
                ],
                "afternoon_low": [
                    {"tpl": "午后客流稀，清点备货够不够明天。", "polarity": "neutral"},
                    {"tpl": "整理操作台，补了调料。", "polarity": "neutral"},
                    {"tpl": "{place}盘点存货，{body}。", "polarity": "neutral"},
                    {"tpl": "街坊路过进来坐了坐，聊了两句。", "polarity": "neutral"},
                    {"tpl": "{pos}", "polarity": "pos"},
                    {"tpl": "剩货压在手里，得盘算损耗。", "polarity": "neg"}
                ],
                "evening_peak": [
                    {"tpl": "晚市客人多，一份接一份出餐。", "polarity": "neutral"},
                    {"tpl": "忙前忙后招呼，收了不少账。", "polarity": "neutral"},
                    {"tpl": "{pos}", "polarity": "pos"},
                    {"tpl": "客流比预期少，备料有点压手。", "polarity": "neg"},
                    {"tpl": "临近收摊，又进来两位客人。", "polarity": "neutral"},
                    {"tpl": "把没卖完的料先收好。", "polarity": "neutral"}
                ],
                "evening": [
                    {"tpl": "晚市还没收摊，又招呼进来一拨客人。", "polarity": "neutral"},
                    {"tpl": "守着灶台把最后几份出完。", "polarity": "neutral"},
                    {"tpl": "盘点当天流水和剩料。", "polarity": "neutral"},
                    {"tpl": "把没卖完的料先收好。", "polarity": "neutral"},
                    {"tpl": "算完今天的账，记在本子上。", "polarity": "neutral"},
                    {"tpl": "{env}，裹了裹外套。", "polarity": "neutral"}
                ],
                "night": [
                    {"tpl": "算了算今天的流水和本钱，记在本子上。", "polarity": "neutral"},
                    {"tpl": "站了一天，腰腿发酸，揉了揉。", "polarity": "neg", "delta": {"health": -2}},
                    {"tpl": "到家放下包，松了口气。", "polarity": "neutral", "ctx": "life"},
                    {"tpl": "做饭或热了点剩菜，慢慢吃。", "polarity": "neutral", "ctx": "life"},
                    {"tpl": "给家里回了条消息，说快到家了。", "polarity": "neutral", "ctx": "life"}
                ],
                "bedtime": [
                    {"tpl": "洗漱完躺下，脑子里还过了过明天的料。", "polarity": "neutral"},
                    {"tpl": "刷了会儿手机，眼皮慢慢沉下来。", "polarity": "neutral"},
                    {"tpl": "把明天要进的货再列一遍。", "polarity": "neutral"},
                    {"tpl": "想起今天剩的损耗，心里记挂着。", "polarity": "neg"},
                    {"tpl": "定好早起闹钟，关灯躺下。", "polarity": "neutral"}
                ],
                "off": [
                    {"stage": "commute", "t": "熄了灶、收拾好摊位，顺着收摊的人流往住处走，街面慢慢空下来。"},
                    {"stage": "commute", "t": "路边小店吃了碗热面，胃里暖过来。"},
                    {"stage": "commute", "t": "买了点菜，盘算明天的备货。"},
                    {"stage": "home", "t": "回到住处，把围裙和物料包挂好。"},
                    {"stage": "home", "t": "到家放下包，松了口气。"},
                    {"stage": "home", "t": "做饭或热了点剩菜，慢慢吃。"},
                    {"stage": "home", "t": "冲掉一天的油烟和疲惫，坐下缓了一会儿。"},
                    {"stage": "bed", "t": "给家里报了声平安，躺下揉了揉腿。"},
                    {"stage": "bed", "t": "洗完澡定好早起闹钟，把明天备货清单列好。"}
                ]
            }
        },
        "mod": [
            {"tpl": "一锅卖得快，客流接连不断。", "polarity": "pos", "cause": False, "mood": 4, "health": 1, "level": "scene"},
            {"tpl": "老顾客进门打招呼，心里热乎。", "polarity": "pos", "cause": False, "mood": 5, "health": 0, "level": "scene"},
            {"tpl": "当天备货刚好用完，损耗不多。", "polarity": "pos", "cause": False, "mood": 3, "health": 1, "level": "scene"},
            {"tpl": "街坊帮着搭了把手，少忙一阵。", "polarity": "pos", "cause": False, "mood": 3, "health": 0, "level": "scene"},
            {"tpl": "补货送得及时，没断料。", "polarity": "pos", "cause": False, "mood": 2, "health": 0, "level": "scene"},
            {"tpl": "客流冷清，备料压在手里。", "polarity": "neg", "cause": True, "mood": -5, "health": -1, "level": "scene"},
            {"tpl": "食材不够新鲜，得挑出来处理。", "polarity": "neg", "cause": True, "mood": -4, "health": -1, "level": "scene"},
            {"tpl": "找零对账差了一截，翻记录核对。", "polarity": "neg", "cause": True, "mood": -3, "health": -1, "level": "scene"},
            {"tpl": "久站备餐，腰腿和肩膀发僵。", "polarity": "neg", "cause": True, "mood": 0, "health": -3, "level": "scene"},
            {"tpl": "设备出点小毛病，耽误出餐。", "polarity": "neg", "cause": True, "mood": -3, "health": -1, "level": "scene"},
            {"tpl": "顺手擦了灶台和台面。", "polarity": "neutral", "cause": False, "mood": 0, "health": 0, "level": "scene"},
            {"tpl": "记了一笔当天流水和备货。", "polarity": "neutral", "cause": False, "mood": 0, "health": 0, "level": "scene"},
            {"tpl": "和供货商对了下第二天的货。", "polarity": "neutral", "cause": False, "mood": 0, "health": 0, "level": "scene"},
            {"tpl": "一份食材不新鲜被挑出，小额损耗。", "polarity": "neg", "cause": True, "mood": -2, "health": 0, "income": -4, "level": "scene"}
        ],
        "decisions": [
            {"id": "s1", "type": "customer", "period": "noon", "time": "12:10",
             "cause": "一位顾客嫌出品分量/价格不合适，在摊前语气不好，说不值这个价。",
             "options": [
                {"label": "先招呼把账讲清", "result": "把用料和定价说明白，顾客态度缓和下来。", "delta": {"mood": 2, "health": -1, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "help": 1}},
                {"label": "按自己生意坚持", "result": "默默听完，按定价走，继续招呼下一位。", "delta": {"mood": -4, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"alone": 1}},
                {"label": "送点小料缓和气氛", "result": "搭一小份配料递过去，把买卖留住。", "delta": {"mood": -2, "health": 0, "hours": 0, "income": -3, "units": 0}, "axis": {"talk": 1, "help": 1}}
             ]},
            {"id": "s2", "type": "solo", "period": "afternoon_low", "time": "15:00",
             "cause": "午后盘点，手头备货够不够、要不要追加采购，店里基本靠你一个人盯。",
             "options": [
                {"label": "先按现有备货走", "result": "不追加进货，先把手里的料用完，压一笔本钱。", "delta": {"mood": -1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"alone": 1, "rest": 1}},
                {"label": "补货备足明天的量", "result": "把第二天常用料备足，本钱压进去一截。", "delta": {"mood": -2, "health": -2, "hours": 0.5, "income": -15, "units": 1}, "axis": {"run": 1}},
                {"label": "看今晚客流再定", "result": "先补少量急用的，余下等晚市看情况再说。", "delta": {"mood": 0, "health": -1, "hours": 0.3, "income": -5, "units": 0}, "axis": {"alone": 1}}
             ]},
            {"id": "s3", "type": "fault", "period": "evening_peak", "time": "18:20",
             "cause": "临近收摊，一份食材不新鲜/灶台设备出了小问题，手头还有客人。",
             "options": [
                {"label": "停下来处理好", "result": "把食材挑出、设备修好，耽误了出餐时间。", "delta": {"mood": -2, "health": -2, "hours": 0.5, "income": -5, "units": 0}, "axis": {"rush": 1}},
                {"label": "先招呼客人回头再修", "result": "先把客人打发，设备问题晚点再排查。", "delta": {"mood": -2, "health": -1, "hours": 0.3, "income": -3, "units": 0}, "axis": {"talk": 1, "alone": 1}},
                {"label": "出问题的份先撤下", "result": "不新鲜的料直接弃掉，宁可不卖也不出问题。", "delta": {"mood": -3, "health": -2, "hours": 0, "income": -6, "units": 0}, "axis": {"alone": 1, "help": 1}}
             ]},
            {"id": "s4", "type": "health", "period": "forenoon", "time": "10:30",
             "cause": "一上午站着备餐，腰腿发酸、被油烟熏得咳，还撑得住，但状态往下掉。",
             "options": [
                {"label": "咬牙接着忙", "result": "带病坚持站着，硬撑着出餐，身体又掉一截。", "delta": {"mood": -2, "health": -6, "hours": 0, "income": 0, "units": 1}, "axis": {"alone": 1, "run": 1}},
                {"label": "坐下歇会儿缓一缓", "result": "坐下喝口水、喘口气，缓一阵再忙。", "delta": {"mood": 1, "health": 2, "hours": 0, "income": 0, "units": -1}, "axis": {"rest": 1}},
                {"label": "少出几单慢点来", "result": "放慢节奏，先把身体稳住再说。", "delta": {"mood": 0, "health": 1, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1, "alone": 1}}
             ]},
            {"id": "s5", "type": "family", "period": "morning_peak", "time": "08:40",
             "cause": "家里来电话，老人或孩子有点事，需要你回去一趟。",
             "options": [
                {"label": "先忙完早市再回", "result": "挂了电话继续忙活，心里一直惦记着家里。", "delta": {"mood": -3, "health": -1, "hours": 0, "income": 0, "units": 0}, "axis": {"alone": 1, "run": 1}},
                {"label": "请家人先照看", "result": "电话里交代清楚，请家人先顶着，晚点再联系。", "delta": {"mood": -1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "help": 1}},
                {"label": "关门回去处理", "result": "当天提前收摊回家，少做一段，流水也少一截。", "delta": {"mood": 1, "health": 0, "hours": -2, "income": -30, "units": -3}, "axis": {"rest": 1, "help": 1}}
             ]},
            {"id": "s6", "type": "pressure", "period": "evening_peak", "time": "18:40",
             "cause": "客流比预期少，备货有压手，当天的盈亏压在这一阵晚市上。",
             "options": [
                {"label": "想办法多揽点客", "result": "吆喝招呼、凑优惠，把晚市拉起来，人更累。", "delta": {"mood": -2, "health": -5, "hours": 2.0, "income": 0, "units": 4}, "axis": {"run": 1, "rush": 1}},
                {"label": "按节奏慢慢守", "result": "不被客流推着走，手上的事按顺序做完。", "delta": {"mood": 0, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "先盘盘算损耗", "result": "沟通当天备货和损耗，不硬撑着揽客。", "delta": {"mood": 1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1}}
             ]},
            {"id": "s7", "type": "rule", "period": "noon", "time": "12:20",
             "cause": "一份食材临近保质期，扔了可惜，用了怕出问题，你怎么处理？",
             "options": [
                {"label": "不新鲜就弃掉", "result": "临期食材直接处理，慢几分、亏一点，心里踏实。", "delta": {"mood": 1, "health": 0, "hours": 0, "income": -6, "units": 0}, "axis": {"talk": 1, "rest": 1}},
                {"label": "凑合接着用", "result": "省了一点本钱，也冒了个风险，卖了但人提心吊胆。", "delta": {"mood": -1, "health": -2, "hours": 0, "income": 5, "units": 0}, "axis": {"rush": 1, "alone": 1}},
                {"label": "看味道再决定", "result": "先尝一点判断能不能留，自己心里留着分寸。", "delta": {"mood": 0, "health": -1, "hours": 0, "income": 3, "units": 0}, "axis": {"alone": 1}}
             ]},
            {"id": "s8", "type": "leisure", "period": "afternoon_low", "time": "15:30",
             "cause": "午后一阵客流稀，这段时间可以自己安排。",
             "options": [
                {"label": "坐下歇会儿喘口气", "result": "坐一坐、喝口水，身体缓过来一些。", "delta": {"mood": 4, "health": 3, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "提前备明天的料", "result": "提前择好明天要用的料，人也多忙一阵。", "delta": {"mood": -1, "health": -3, "hours": 0.6, "income": 0, "units": 1}, "axis": {"run": 1}},
                {"label": "把台面归整一遍", "result": "把操作台和物料归整一遍，不多不少。", "delta": {"mood": 1, "health": -1, "hours": 0.8, "income": 0, "units": 1}, "axis": {"run": 0.5}}
             ]},
            {"id": "s9", "type": "overtime", "period": "evening_peak", "time": "19:10",
             "cause": "手上还有尾料，问要不要延长营业时间，再守一阵晚市。",
             "options": [
                {"label": "到点收摊", "result": "按点熄灶收摊，明天再守。", "delta": {"mood": 0, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "再守两小时", "result": "多守一阵晚市，多结几单，身体透支一截。", "delta": {"mood": -2, "health": -5, "hours": 2.0, "income": 0, "units": 4}, "axis": {"run": 1}},
                {"label": "帮邻里搭个手", "result": "顺路给隔壁忙不过来的街坊搭个手，对方记了人情，自己多站一阵。", "delta": {"mood": 5, "health": -2, "hours": 0.5, "income": 0, "units": 1}, "axis": {"help": 1}}
             ]},
            {"id": "s10", "type": "rest", "period": "noon", "time": "13:10",
             "cause": "忙完午高峰，店里难得空一阵，这一阵你打算怎么歇？",
             "options": [
                {"label": "坐下靠会儿眯一会儿", "result": "坐着补了口水，腰腿缓过来一截。", "delta": {"mood": 2, "health": 2, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "站着门口透透气", "result": "出去走两步、呼吸下新鲜空气，肩膀活动开。", "delta": {"mood": 1, "health": 1, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "不歇，接着备料", "result": "不敢停，继续备下一拨料，身体又紧了一截。", "delta": {"mood": -1, "health": -2, "hours": 0, "income": 0, "units": 1}, "axis": {"run": 1, "alone": 1}}
             ]},
            {"id": "s11", "type": "leisure", "period": "night", "time": "21:30",
             "cause": "收摊回到住处，天已经黑透，这一晚怎么安排？",
             "options": [
                {"label": "热饭早点休息", "result": "到家简单吃点，收拾完躺下，脑子松下来。", "delta": {"mood": 2, "health": 2, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "约街坊朋友坐坐", "result": "跟邻里出去吃了顿、聊了聊，心情舒展。", "delta": {"mood": 1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "help": 1}},
                {"label": "盘算明天备货", "result": "回家又算了算明天的料和本钱，心里记着待办。", "delta": {"mood": -1, "health": -1, "hours": 0, "income": 0, "units": 0}, "axis": {"run": 1}}
             ]}
        ]
    },
    # ==================== 11. 仓储分拣小时工（临时日结·计件·无底薪） ====================
    {
        "id": "warehouse_sorter",
        "name": "分拣小时工",
        "cat": "4-03",
        "pay": {"model": "piece", "unitName": "件", "perUnit": 0.8, "baseUnits": 260,
                "baseHours": 8.0, "baseIncome": 208, "deduct": 0},
        "persona": [
            {"role": "分拣小时工 · 男 · 31 岁 · 城郊", "sub": "临时日结 · 高中/初中 · 已婚 · 租房",
             "tags": [["stat", "统计：性别/年龄/区域/城乡/教育"], ["prob", "概率：婚姻/居住"], ["scene", "情景：分拣/返工/事件"]]},
            {"role": "分拣小时工 · 女 · 45 岁 · 县城", "sub": "临时日结 · 初中 · 已婚 · 两个孩子 · 与家人同住",
             "tags": [["stat", "统计：性别/年龄/区域/城乡/教育"], ["prob", "概率：婚姻/子女"], ["scene", "情景：分拣/返工/事件"]]}
        ],
        "baseline": {
            "health": 64, "mood": 60, "hours": 8.0, "income": 208, "units": 260, "deliver": "分拣 260 件",
            "subHealth": "重复搬运，腰腿和手偏累", "subMood": "出力气干活，累但踏实",
            "incomeSub": "计件 0 起累计，约 ¥0.8/件", "hoursSub": "在岗时长含分拣与复核", "deliverSub": "分拣 260 件",
            "ordersJ": "件量中位", "hoursJ": "标准工时", "incomeJ": "日结计件区间", "deliverJ": "分拣平稳",
            "conclude": "在岗约 8 小时，分拣件量处于中位；收入按件从 0 累计，当天重复搬运，节奏由分拣线推着走。",
            "eval": "一天在分拣线和货堆之间来回，扫码、搬箱、返工不断；收入靠件量一件一件堆，没活干当天就没有收入。"
        },
        "profile": {
            "workForm": "重复搬运", "coopDensity": "低", "coopForm": "各干各的分拣线", "lunch": "仓库休息区",
            "pressure": "分拣速度与返工扣罚", "social": "监工、同线工人", "bodyLoad": "重复搬运"
        },
        "voices": {
            "help": {"name": "同线搭把手的人", "sentence": "旁边工人忙不过来你帮着搭一手、挪个箱，大家互相照应。", "soul": "你帮同线搬的这几箱，哪天手磨破了谁替你顶一阵？", "line": "忙时你帮同线搭个手、挪个箱，{units} 件里有几箱是帮旁人分担的；流水线上的人情，累到站不住时才记得。"},
            "talk": {"name": "先把话说开的人", "sentence": "监工催得急、同线有误会，你先把情况讲清楚，把争执换成商量。", "soul": "这一班的顺，是沟通换来的，还是活本来就好干？", "line": "监工催得急，你先把话说开，{units} 件的进度是你一句句商量着来的。"},
            "run": {"name": "跟着分拣线跑的人", "sentence": "你把节奏压在件量和速度上，一箱接一箱往前赶。", "soul": "赶出来的这些件，换成了计件，还是被累掉的那把力气？", "line": "今天搬了 {hours} 小时、分了 {units} 件，节奏压在件量和速度上，一箱接一箱往前赶。"},
            "rest": {"name": "搬得住也歇得住的人", "sentence": "工间你肯停下来缓一缓，没把连轴搬当成铁打的。", "soul": "这片刻歇着，是偷懒，还是腰腿在求你别再硬搬？", "line": "工间你肯停下来缓一缓，{units} 件没有硬扛满，状态还收得住。"},
            "neutral": {"name": "稳稳分完一天的小时工", "sentence": "按分拣线把今天的件分完，不疾不徐。", "soul": "你搬过的这些箱子，在多少人手里只是一个待取的包裹？", "line": "按分拣线分完今天 {units} 件，不疾不徐，和仓里多数小时工的一天差不多。"}
        },
        "events": {
            "pool": {
                "action": ["扫码分拣", "搬箱上架", "封箱打包", "复核货单", "整理货位", "搬运周转筐"],
                "place": ["分拣线", "货道", "打包台", "复核区", "货堆边", "传送带旁"],
                "env": ["仓库有点闷", "灯带一直亮着", "风不大", "外面天擦黑", "地面有点滑", "货架比较高"],
                "body": ["腰腿发酸", "手有点磨破", "精神尚可", "肩膀发酸", "脑子清楚"],
                "pos": ["分拣速度跟得上", "同线工人让了个位", "货单核对顺利", "打包一批顺畅", "监工没挑毛病", "周转筐接得顺"],
                "neg": ["被监工催进度", "分错一件要返工", "货堆压住通道", "搬久了手疼", "传送带卡了一下", "临期加量"]
            },
            "slots": {
                "wake": [
                    {"tpl": "早起赶去仓库，签到换工服。", "polarity": "neutral"},
                    {"tpl": "路上啃了个包子，垫一口再干活。", "polarity": "neutral"},
                    {"tpl": "{pos}", "polarity": "pos"},
                    {"tpl": "到岗先{action}，看了眼今天的货量。", "polarity": "neutral"},
                    {"tpl": "手机弹出天气，{env}。", "polarity": "neutral"},
                    {"tpl": "起得太早，到岗还有点发懵，先喝了口水。", "polarity": "neg", "delta": {"health": -2}}
                ],
                "morning_peak": [
                    {"tpl": "传送带一开，货物顺着线流过来。", "polarity": "neutral"},
                    {"tpl": "分拣线两头忙，手脚得跟上。", "polarity": "neutral"},
                    {"tpl": "{place}，你{action}。", "polarity": "neutral"},
                    {"tpl": "监工走了一圈，交代了当天要求。", "polarity": "neutral"},
                    {"tpl": "两件货分岔，先拎起先到的。", "polarity": "neg"},
                    {"tpl": "{pos}", "polarity": "pos"}
                ],
                "forenoon": [
                    {"tpl": "扫完一批货，搬去对应货位。", "polarity": "neutral"},
                    {"tpl": "回分拣线接着打下一批。", "polarity": "neutral"},
                    {"tpl": "{place}，你{action}。", "polarity": "neutral"},
                    {"tpl": "复核前又核对了一遍货单，怕分错。", "polarity": "neutral"},
                    {"tpl": "{pos}", "polarity": "pos"},
                    {"tpl": "分错一件，得退回重新分拣。", "polarity": "neg"}
                ],
                "noon": [
                    {"tpl": "工间吃饭，和同线工人蹲边上歇着。", "polarity": "neutral"},
                    {"tpl": "坐下歇了会儿，{body}。", "polarity": "neutral"},
                    {"tpl": "没顾上歇，又催着上分拣线。", "polarity": "neg"},
                    {"tpl": "{pos}", "polarity": "pos"},
                    {"tpl": "翻了翻手机，回了条家里消息。", "polarity": "neutral"},
                    {"tpl": "把上午没分完的筐先归整。", "polarity": "neutral"}
                ],
                "afternoon_low": [
                    {"tpl": "按要求补下午的货位，分了一批。", "polarity": "neutral"},
                    {"tpl": "接到加量通知，记了下分拣要求。", "polarity": "neutral"},
                    {"tpl": "{place}搬运周转筐，{body}。", "polarity": "neutral"},
                    {"tpl": "旁边货堆压住通道，帮忙挪了挪。", "polarity": "neutral"},
                    {"tpl": "{pos}", "polarity": "pos"},
                    {"tpl": "一件货复核对不上，翻记录找。", "polarity": "neg"}
                ],
                "evening_peak": [
                    {"tpl": "下班前汇总当天分拣件数，对账。", "polarity": "neutral"},
                    {"tpl": "同线工人请教一件货怎么分。", "polarity": "neutral"},
                    {"tpl": "{pos}", "polarity": "pos"},
                    {"tpl": "监工催问这一班的件量进度。", "polarity": "neg"},
                    {"tpl": "临近收仓，又补来一批货。", "polarity": "neutral"},
                    {"tpl": "把没分完的筐先收好。", "polarity": "neutral"}
                ],
                "evening": [
                    {"tpl": "临近收仓，又补来一批货，接着分。", "polarity": "neutral"},
                    {"tpl": "分拣线最后一批，搬完清点件数。", "polarity": "neutral"},
                    {"tpl": "同线工人请教一件货怎么分。", "polarity": "neutral"},
                    {"tpl": "把没分完的筐先收好。", "polarity": "neutral"},
                    {"tpl": "核对当天件量，准备对账。", "polarity": "neutral"},
                    {"tpl": "{env}，裹了裹外套。", "polarity": "neutral"}
                ],
                "night": [
                    {"tpl": "看了眼日结件数，盘算明天有没有活。", "polarity": "neutral"},
                    {"tpl": "搬了一天，腰腿发酸，揉了揉。", "polarity": "neg", "delta": {"health": -2}},
                    {"tpl": "到家放下包，松了口气。", "polarity": "neutral", "ctx": "life"},
                    {"tpl": "做饭或热了点剩菜，慢慢吃。", "polarity": "neutral", "ctx": "life"},
                    {"tpl": "给家里回了条消息，说已到家。", "polarity": "neutral", "ctx": "life"}
                ],
                "bedtime": [
                    {"tpl": "洗漱完躺下，脑子里还过了过明天的活。", "polarity": "neutral"},
                    {"tpl": "刷了会儿手机，眼皮慢慢沉下来。", "polarity": "neutral"},
                    {"tpl": "把明天要带的手套和水杯备好。", "polarity": "neutral"},
                    {"tpl": "想起白天一件返工的货，心里记挂着。", "polarity": "neg"},
                    {"tpl": "定好闹钟，关灯躺下。", "polarity": "neutral"}
                ],
                "off": [
                    {"stage": "commute", "t": "交完工牌，顺着收仓的人流往仓库外走，传送带慢慢停了。"},
                    {"stage": "commute", "t": "路边小店吃了碗热面，胃里暖过来。"},
                    {"stage": "commute", "t": "买了点吃的，盘算晚上做点什么。"},
                    {"stage": "home", "t": "回到住处，把手套和工服包挂好。"},
                    {"stage": "home", "t": "到家放下包，松了口气。"},
                    {"stage": "home", "t": "做饭或热了点剩菜，慢慢吃。"},
                    {"stage": "home", "t": "冲掉一天的灰和疲惫，坐下缓了一会儿。"},
                    {"stage": "bed", "t": "给家里报了声平安，躺下揉了揉腿。"},
                    {"stage": "bed", "t": "洗完澡定好闹钟，把明天要带的东西备好。"}
                ]
            }
        },
        "mod": [
            {"tpl": "分拣速度跟得上，一批接一批。", "polarity": "pos", "cause": False, "mood": 4, "health": 1, "level": "scene"},
            {"tpl": "同线工人让了个位，少搬一趟。", "polarity": "pos", "cause": False, "mood": 3, "health": 0, "level": "scene"},
            {"tpl": "当天件量提前分完，节奏从容。", "polarity": "pos", "cause": False, "mood": 3, "health": 1, "level": "scene"},
            {"tpl": "货单核对顺利，一次对上。", "polarity": "pos", "cause": False, "mood": 2, "health": 0, "level": "scene"},
            {"tpl": "周转筐接得顺，没压通道。", "polarity": "pos", "cause": False, "mood": 2, "health": 0, "level": "scene"},
            {"tpl": "被监工催进度，心里不痛快。", "polarity": "neg", "cause": True, "mood": -5, "health": -1, "level": "scene"},
            {"tpl": "分错一件要返工，得退回去重分。", "polarity": "neg", "cause": True, "mood": -4, "health": -1, "level": "scene"},
            {"tpl": "复核对不上，翻记录核对了一阵。", "polarity": "neg", "cause": True, "mood": -3, "health": -1, "level": "scene"},
            {"tpl": "搬了一天，腰腿和手发僵。", "polarity": "neg", "cause": True, "mood": 0, "health": -3, "level": "scene"},
            {"tpl": "传送带卡了一下，耽误出活。", "polarity": "neg", "cause": True, "mood": -3, "health": -1, "level": "scene"},
            {"tpl": "顺手整理了货位和周转筐。", "polarity": "neutral", "cause": False, "mood": 0, "health": 0, "level": "scene"},
            {"tpl": "记了一笔当天分拣件数。", "polarity": "neutral", "cause": False, "mood": 0, "health": 0, "level": "scene"},
            {"tpl": "和同线工人对了下一批货的流向。", "polarity": "neutral", "cause": False, "mood": 0, "health": 0, "level": "scene"},
            {"tpl": "一件错分被退回，计件扣了几块。", "polarity": "neg", "cause": True, "mood": -2, "health": 0, "income": -4, "level": "scene"}
        ],
        "decisions": [
            {"id": "w1", "type": "task_conflict", "period": "noon", "time": "11:52",
             "cause": "两堆货同时压过来，分拣线只有一条，先分哪一边都有延误风险。",
             "options": [
                {"label": "先分近的一堆", "result": "近堆先清掉，远堆压后返工，自己手上紧一截。", "delta": {"mood": -4, "health": -2, "hours": 0, "income": 0, "units": 0}, "axis": {"rush": 1, "alone": 1}},
                {"label": "两堆都接着搬", "result": "两头兼顾，件量都慢一截，人也更累。", "delta": {"mood": -8, "health": -5, "hours": 0, "income": 0, "units": 0}, "axis": {"alone": 1}},
                {"label": "和监工商量排序", "result": "沟通两堆货的先后，按优先级分流分拣。", "delta": {"mood": -2, "health": -1, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "help": 1}}
             ]},
            {"id": "w2", "type": "solo", "period": "afternoon_low", "time": "15:00",
             "cause": "下午要赶自己这条线的件量，旁边没人替你，要不要加快抢件。",
             "options": [
                {"label": "按自己速度搬", "result": "不抢件，先保不出错，件量稳一点。", "delta": {"mood": -1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"alone": 1, "rest": 1}},
                {"label": "加快抢几件量", "result": "手底下赶起来，多抢几件，人也更累。", "delta": {"mood": -2, "health": -3, "hours": 0.6, "income": 0, "units": 4}, "axis": {"run": 1, "rush": 1}},
                {"label": "稳一件是一件", "result": "不贪快，先把分对，出错了再返工更亏。", "delta": {"mood": 0, "health": -1, "hours": 0.3, "income": 0, "units": 1}, "axis": {"alone": 1}}
             ]},
            {"id": "w3", "type": "fault", "period": "evening_peak", "time": "18:20",
             "cause": "临近收仓，一件货分错/包装破损，复核处要退回返工。",
             "options": [
                {"label": "留下来返工改好", "result": "停下来把货分对、包装修好，耽误了收仓时间。", "delta": {"mood": -2, "health": -2, "hours": 0.5, "income": -4, "units": 0}, "axis": {"rush": 1}},
                {"label": "找同线一起核对", "result": "请旁边工人帮忙对照货单，等人搭把手。", "delta": {"mood": -2, "health": -1, "hours": 0.3, "income": -2, "units": 0}, "axis": {"talk": 1, "help": 1}},
                {"label": "先收着明天再改", "result": "手头货先记下，明天上班再复核处理。", "delta": {"mood": -3, "health": -2, "hours": 0, "income": -3, "units": 0}, "axis": {"alone": 1}}
             ]},
            {"id": "w4", "type": "health", "period": "forenoon", "time": "10:30",
             "cause": "一上午搬箱，腰腿发酸、手磨得发疼，还撑得住，但状态往下掉。",
             "options": [
                {"label": "咬牙接着搬", "result": "带病坚持站着，硬撑着赶件量，身体又掉一截。", "delta": {"mood": -2, "health": -6, "hours": 0, "income": 0, "units": 1}, "axis": {"alone": 1, "run": 1}},
                {"label": "工间歇会儿缓一缓", "result": "停下来活动一下、喝口水，缓一阵再搬。", "delta": {"mood": 1, "health": 2, "hours": 0, "income": 0, "units": -1}, "axis": {"rest": 1}},
                {"label": "和监工说慢点来", "result": "说明身体情况，先安排轻一点的货位。", "delta": {"mood": 0, "health": 1, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "help": 1}}
             ]},
            {"id": "w5", "type": "family", "period": "morning_peak", "time": "08:40",
             "cause": "家里来电话，老人或孩子有点事，需要你回去一趟。",
             "options": [
                {"label": "先搬完上午再回", "result": "挂了电话继续搬货，心里一直惦记着家里。", "delta": {"mood": -3, "health": -1, "hours": 0, "income": 0, "units": 0}, "axis": {"alone": 1, "run": 1}},
                {"label": "请家人先照看", "result": "电话里交代清楚，请家人先顶着，晚点再联系。", "delta": {"mood": -1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "help": 1}},
                {"label": "请假回去处理", "result": "当天提前离岗回家，少搬一段，件量也落下一截。", "delta": {"mood": 1, "health": 0, "hours": -2, "income": 0, "units": -3}, "axis": {"rest": 1, "help": 1}}
             ]},
            {"id": "w6", "type": "pressure", "period": "evening_peak", "time": "18:40",
             "cause": "监工在催这一班的件量，计件排名一个劲往前赶。",
             "options": [
                {"label": "跟着冲一波件量", "result": "多搬晚市尾货冲排名，身体透支一截。", "delta": {"mood": -2, "health": -5, "hours": 2.0, "income": 0, "units": 5}, "axis": {"run": 1, "rush": 1}},
                {"label": "按自己节奏来", "result": "不被排名推着走，搬到自己的量就收。", "delta": {"mood": 0, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "和监工说明状态", "result": "沟通今天身体和节奏，不硬扛着冲。", "delta": {"mood": 1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1}}
             ]},
            {"id": "w7", "type": "rule", "period": "noon", "time": "12:20",
             "cause": "一件货漏扫/错分，监工没看见，能不能先蒙混过去。",
             "options": [
                {"label": "按规矩补扫分对", "result": "按规程补扫、分对，慢几分，心里踏实。", "delta": {"mood": 1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "rest": 1}},
                {"label": "先混过去再说", "result": "省了点工夫，也冒了个风险，分错了隐患留下。", "delta": {"mood": -1, "health": -2, "hours": 0, "income": 2, "units": 0}, "axis": {"rush": 1, "alone": 1}},
                {"label": "看货位再决定", "result": "先判断这件货影响面，自己心里留着分寸。", "delta": {"mood": 0, "health": -1, "hours": 0, "income": 1, "units": 0}, "axis": {"alone": 1}}
             ]},
            {"id": "w8", "type": "leisure", "period": "afternoon_low", "time": "15:30",
             "cause": "下午一阵货不多，这段时间可以自己安排。",
             "options": [
                {"label": "停下歇会儿喘口气", "result": "站一站、喝口水，身体缓过来一些。", "delta": {"mood": 4, "health": 3, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "提前多搬一批", "result": "提前搬一批待分的货，人也多忙一阵。", "delta": {"mood": -1, "health": -3, "hours": 0.6, "income": 0, "units": 4}, "axis": {"run": 1}},
                {"label": "把货位归整一遍", "result": "把零散货位归整一遍，不多不少。", "delta": {"mood": 1, "health": -1, "hours": 0.8, "income": 0, "units": 2}, "axis": {"run": 0.5}}
             ]},
            {"id": "w9", "type": "overtime", "period": "evening_peak", "time": "19:10",
             "cause": "手上还有尾货，监工问要不要留下来加班，再分一段。",
             "options": [
                {"label": "到点下班", "result": "按点收仓，明天再搬。", "delta": {"mood": 0, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "再加两小时班", "result": "多搬晚市尾货，多结几件，身体透支一截。", "delta": {"mood": -2, "health": -5, "hours": 2.0, "income": 0, "units": 5}, "axis": {"run": 1}},
                {"label": "帮同线搬几箱", "result": "顺路替疲惫的同线搬几箱，对方记了人情，自己多站一阵。", "delta": {"mood": 5, "health": -2, "hours": 0.5, "income": 0, "units": 2}, "axis": {"help": 1}}
             ]},
            {"id": "w10", "type": "rest", "period": "noon", "time": "13:10",
             "cause": "工间难得缓口气，分拣线边上能歇的地方不多，这一阵你打算怎么歇？",
             "options": [
                {"label": "找地方蹲靠十分钟", "result": "坐着补了口水，腰腿缓过来一截。", "delta": {"mood": 2, "health": 2, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "站着活动下手脚", "result": "站起来走两步，肩膀和手腕活动开。", "delta": {"mood": 1, "health": 1, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "不歇，接着搬", "result": "不敢停，继续搬下一批，身体又紧了一截。", "delta": {"mood": -1, "health": -2, "hours": 0, "income": 0, "units": 1}, "axis": {"run": 1, "alone": 1}}
             ]},
            {"id": "w11", "type": "leisure", "period": "night", "time": "21:30",
             "cause": "收工回到住处，天已经黑透，这一晚怎么安排？",
             "options": [
                {"label": "冲个热水澡早点躺下", "result": "洗去一天的疲惫，腰腿松下来，睡个安稳觉。", "delta": {"mood": 2, "health": 2, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "刷会儿手机再睡", "result": "躺着刷了一会儿短视频，精神头散了些，睡得晚了一点。", "delta": {"mood": 1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"alone": 1}},
                {"label": "琢磨明天有没有活", "result": "盘算明天哪个仓要人，心里有了数，躺得稍晚。", "delta": {"mood": -1, "health": -1, "hours": 0, "income": 0, "units": 0}, "axis": {"run": 1}}
             ]}
        ]
    },

    # ==================== 12. 夜班护士（夜班跨午夜 · 月薪 + 夜班补贴） ====================
    {
        "id": "night_nurse",
        "name": "夜班护士",
        "cat": "2-07",
        "pay": {"model": "salary", "unitName": "人次", "baseMonthly": 8000, "workDays": 21.75,
                "baseHours": 10.0, "baseUnits": 18, "baseIncome": 368},
        "persona": [
            {"role": "夜班护士 · 女 · 26 岁 · 省会", "sub": "本科 · 未婚 · 租房 · 临床护理",
             "tags": [["stat", "统计：性别/年龄/区域/学历/行业"], ["prob", "概率：婚姻/居住"], ["scene", "情景：查房/给药/突发"]]},
            {"role": "夜班护士 · 女 · 34 岁 · 地市", "sub": "已婚 · 一个学龄子女 · 与家人同住 · 本科",
             "tags": [["stat", "统计：性别/年龄/区域/学历/行业"], ["prob", "概率：婚姻/子女"], ["scene", "情景：查房/给药/突发"]]}
        ],
        "baseline": {
            "health": 66, "mood": 64, "hours": 10.0, "income": 368, "units": 18, "deliver": "护理查房 18 人次",
            "subHealth": "夜间值守，生物钟颠倒，腰腿酸胀", "subMood": "节奏紧绷，偶有突发烦心",
            "incomeSub": "日底薪约 ¥368（月薪折算）+ 夜班补贴", "hoursSub": "夜班时长含交接班与巡房", "deliverSub": "护理查房 18 人次",
            "ordersJ": "人次中位", "hoursJ": "长于白班", "incomeJ": "事业编区间内", "deliverJ": "值守平稳",
            "conclude": "夜班约 10 小时，护理查房处于中位；收入以固定基薪加夜班补贴为主，夜里随时要应对突发。",
            "eval": "大半夜里在病房、护士站和抢救室之间转，给药、巡房、记录来回盯；收入靠编制内基薪加夜班补贴，稳定性强。"
        },
        "profile": {
            "workForm": "夜间值守", "coopDensity": "中", "coopForm": "医护搭班与交接班", "lunch": "护士站值班室椅子上",
            "pressure": "夜间突发与监护", "social": "患者、家属、搭班医护", "bodyLoad": "巡房站立"
        },
        "voices": {
            "help": {"name": "搭班顶一阵的人", "sentence": "搭班护士忙不过来时你多巡一房、顶一阵床位，大家互相补台。", "soul": "你替搭班盯的这几床，哪个后半夜忙起来谁来替你？", "line": "忙时你替搭班多巡一房、顶一阵床位，{units} 人次里有一桩是帮班组分担的；病房里的人情，交班前才记得起来。"},
            "talk": {"name": "先把话说稳的人", "sentence": "家属有情绪，你先把护理安排和注意事项讲明白，把争执换成解释。", "soul": "这一晚守得顺，是耐心讲出来的，还是患者本身就稳？", "line": "家属有情绪，你先把护理安排讲清楚，{units} 人次的沟通是你一句句说明白的。"},
            "run": {"name": "盯着病情走的人", "sentence": "你把心思压在监护和巡房上，一有动静就先过去看。", "soul": "赶出来的这几趟巡房，是盯住了变化，还是只是走了个过场？", "line": "今晚守了 {hours} 小时、巡房 {units} 人次，心思压在监护和记录上，一有动静先过去看。"},
            "rest": {"name": "空档歇得住的人", "sentence": "后半夜难得安静，你肯在护士站坐一会儿缓口气，没把连轴转当常态。", "soul": "这片刻坐着，是喘口气，还是腰腿在提醒你别再硬撑？", "line": "后半夜难得安静，你肯坐一会儿缓口气，{units} 人次没有硬扛满，状态还收得住。"},
            "neutral": {"name": "稳稳值完夜班的护士", "sentence": "按流程把今夜的查房和给药做完，不急不躁。", "soul": "你记下的这些护理单，在多少个夜里只是一次平稳值守？", "line": "按流程值完今夜 {units} 人次，不急不躁，和多数夜班护士的一晚差不多。"}
        },
        "events": {
            "pool": {
                "action": ["核对医嘱", "给药输液", "巡房测生命体征", "记录护理单", "更换液体", "整理抢救车"],
                "place": ["护士站", "病房走廊", "抢救室", "病房", "治疗室", "换药室"],
                "env": ["走廊灯调得暗", "监护仪滴答响", "夜里有点凉", "窗外漆黑", "病房安静", "楼道只有脚步声"],
                "body": ["腰腿发酸", "眼睛发涩", "脑子发沉", "嗓子发干", "肩颈发紧"],
                "pos": ["家属一句理解", "患者睡得安稳", "搭班帮着顶了一阵", "护理记录一次写完", "交班顺畅", "收到一句认可"],
                "neg": ["家属情绪激动", "患者病情反复", "呼叫铃接连响起", "连轴转没歇脚", "久站腰发硬", "临时加收急诊"]
            },
            "slots": {
                "wake": [
                    {"tpl": "傍晚起床，换上护士服准备去上夜班。", "polarity": "neutral"},
                    {"tpl": "出门前扒了口晚饭，怕后半夜饿。", "polarity": "neutral"},
                    {"tpl": "{env}，骑车往医院赶。", "polarity": "neutral"},
                    {"tpl": "没歇够，{body}，在更衣室缓了缓。", "polarity": "neg", "delta": {"health": -1}}
                ],
                "evening_peak": [
                    {"tpl": "和白班护士交接床旁情况，逐床核对医嘱。", "polarity": "neutral"},
                    {"tpl": "{place}，你{action}。", "polarity": "neutral"},
                    {"tpl": "新来患者安置床位，测了生命体征。", "polarity": "neutral"},
                    {"tpl": "{pos}", "polarity": "pos"},
                    {"tpl": "两床同时有情况，脚步先往哪边跑。", "polarity": "neg"},
                    {"tpl": "护理单和体温记录核对一遍。", "polarity": "neutral"}
                ],
                "evening": [
                    {"tpl": "按班次巡房，给卧床患者翻身、换液。", "polarity": "neutral"},
                    {"tpl": "{place}，你{action}。", "polarity": "neutral"},
                    {"tpl": "家属询问用药和注意事项，你耐心说明。", "polarity": "neutral"},
                    {"tpl": "呼叫铃响了，快步过去看情况。", "polarity": "neutral"},
                    {"tpl": "{pos}", "polarity": "pos"},
                    {"tpl": "夜里连轴转，脚没怎么沾地。", "polarity": "neg", "delta": {"health": -1}}
                ],
                "night": [
                    {"tpl": "深夜监护仪响了，过去查看患者指标。", "polarity": "neutral"},
                    {"tpl": "急诊临时收进患者，帮忙安置和观察。", "polarity": "neutral"},
                    {"tpl": "记录夜里的体征和出入量，逐项填好。", "polarity": "neutral"},
                    {"tpl": "{place}，你{action}。", "polarity": "neutral"},
                    {"tpl": "{neg}", "polarity": "neg"},
                    {"tpl": "患者睡得安稳，巡房脚步放轻。", "polarity": "pos"}
                ],
                "late_night": [
                    {"tpl": "凌晨病房安静，隔一阵出去巡一圈。", "polarity": "neutral"},
                    {"tpl": "一位老人起夜不稳，上前扶住安顿。", "polarity": "neutral"},
                    {"tpl": "后半夜脑子发沉，掐了掐眉心。", "polarity": "neg", "delta": {"health": -1}},
                    {"tpl": "{place}，你{action}。", "polarity": "neutral"},
                    {"tpl": "突发情况处理完，跟着医生核对医嘱。", "polarity": "neutral"},
                    {"tpl": "{neg}", "polarity": "neg"}
                ],
                "late_dawn": [
                    {"tpl": "天快亮，给患者测晨间血压和体温。", "polarity": "neutral"},
                    {"tpl": "整理夜间护理记录，准备交班材料。", "polarity": "neutral"},
                    {"tpl": "{body}，扶着护士站台面歇了口气。", "polarity": "neg", "delta": {"health": -1}},
                    {"tpl": "协助晨间洗漱、翻身，换好床单。", "polarity": "neutral"},
                    {"tpl": "{pos}", "polarity": "pos"},
                    {"tpl": "把夜里的异常情况逐条列清，留给白班。", "polarity": "neutral"}
                ],
                "morning_peak": [
                    {"tpl": "白班护士到岗，床旁交接夜间情况。", "polarity": "neutral"},
                    {"tpl": "逐项交代床位注意事项和待办。", "polarity": "neutral"},
                    {"tpl": "{pos}", "polarity": "pos"},
                    {"tpl": "交班前又核对了一遍护理记录。", "polarity": "neutral"}
                ],
                "bedtime": [
                    {"tpl": "交完班换下护士服，往家走。", "polarity": "neutral", "ctx": "life"},
                    {"tpl": "天大亮，街上人多，你却困得厉害。", "polarity": "neg", "ctx": "life"},
                    {"tpl": "到家卸下夜班的乏，准备补觉。", "polarity": "neutral", "ctx": "life"}
                ],
                "off": [
                    {"stage": "commute", "t": "走出住院部，晨光已经铺在路面上，脚步发沉。"},
                    {"stage": "commute", "t": "路边买了份早点，准备回家吃完就睡。"},
                    {"stage": "home", "t": "回到住处，把护士服和工牌一件件收好。"},
                    {"stage": "home", "t": "拉上遮光帘，屋里暗下来，准备补一觉。"},
                    {"stage": "bed", "t": "躺下揉了揉酸胀的腰腿，后半夜的监护声还在耳边。"},
                    {"stage": "bed", "t": "定好闹钟，把下一班要带的东西备齐。"}
                ]
            }
        },
        "mod": [
            {"tpl": "搭班护士帮着顶了一阵床位，缓过来一截。", "polarity": "pos", "cause": False, "mood": 4, "health": 2, "level": "scene"},
            {"tpl": "家属理解护理安排，道了声辛苦。", "polarity": "pos", "cause": False, "mood": 5, "health": 0, "level": "scene"},
            {"tpl": "一夜巡房平稳，记录一次写完。", "polarity": "pos", "cause": False, "mood": 3, "health": 1, "level": "scene"},
            {"tpl": "患者睡得安稳，监护指标正常。", "polarity": "pos", "cause": False, "mood": 3, "health": 0, "level": "scene"},
            {"tpl": "家属对用药有误会，解释了半天。", "polarity": "neg", "cause": True, "mood": -5, "health": 0, "level": "scene"},
            {"tpl": "患者病情反复，连夜盯着指标变化。", "polarity": "neg", "cause": True, "mood": -4, "health": -1, "level": "scene"},
            {"tpl": "呼叫铃接连响起，脚不沾地。", "polarity": "neg", "cause": True, "mood": -4, "health": -2, "level": "scene"},
            {"tpl": "久坐久站，腰腿和下肢发胀。", "polarity": "neg", "cause": True, "mood": 0, "health": -3, "level": "scene"},
            {"tpl": "后半夜脑子发沉，反应慢了半拍。", "polarity": "neg", "cause": True, "mood": -2, "health": -1, "level": "scene"},
            {"tpl": "核对医嘱时多看了一遍，没出差错。", "polarity": "neutral", "cause": False, "mood": 0, "health": 0, "level": "scene"},
            {"tpl": "整理了治疗室的液体和耗材。", "polarity": "neutral", "cause": False, "mood": 0, "health": 0, "level": "scene"},
            {"tpl": "记了一笔今夜的巡房人次和时长。", "polarity": "neutral", "cause": False, "mood": 0, "health": 0, "level": "scene"}
        ],
        "decisions": [
            {"id": "n1", "type": "task_conflict", "period": "evening_peak", "time": "20:10",
             "cause": "接班两床同时有情况，一边要换液，一边在按铃。你先顾哪边？",
             "options": [
                {"label": "先处理按铃的一床", "result": "先过去查看呼叫的患者，另一床稍后补换液。", "delta": {"mood": -2, "health": -2, "hours": 0, "income": 0, "units": 1}, "axis": {"rush": 1, "alone": 1}},
                {"label": "先换急的一床液体", "result": "先把需要紧急补液的床位处理完，再回应呼叫。", "delta": {"mood": -2, "health": -2, "hours": 0, "income": 0, "units": 1}, "axis": {"run": 1}},
                {"label": "喊搭班分头看", "result": "招呼搭班护士分头盯两床，互相补台。", "delta": {"mood": 1, "health": -1, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "help": 1}}
             ]},
            {"id": "n2", "type": "customer", "period": "night", "time": "22:40",
             "cause": "家属对用药和护理有疑问，情绪有点上来，在护士站争执。",
             "options": [
                {"label": "讲清医嘱和注意事项", "result": "把用药原因和护理安排逐条说明，家属缓和下来。", "delta": {"mood": 2, "health": -1, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "help": 1}},
                {"label": "不争执听着", "result": "默默听完，把情绪压下，继续盯着病房。", "delta": {"mood": -4, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"alone": 1}},
                {"label": "请医生出面解释", "result": "把情况交值班医生，由专业口径再说明一遍。", "delta": {"mood": -2, "health": 0, "hours": 0, "income": -2, "units": 0}, "axis": {"talk": 1}}
             ]},
            {"id": "n3", "type": "coop", "period": "evening", "time": "21:20",
             "cause": "搭班护士临时要去处理抢救室，手头几床请你多盯着一阵。",
             "options": [
                {"label": "应下来多巡一房", "result": "接过这几床的巡房和记录，帮班组顶一阵。", "delta": {"mood": -1, "health": -2, "hours": 0.5, "income": 0, "units": 1}, "axis": {"help": 1, "run": 1}},
                {"label": "交代清楚再接", "result": "问明床旁情况和注意事项，再接手盯房。", "delta": {"mood": 0, "health": -1, "hours": 0.2, "income": 0, "units": 0}, "axis": {"talk": 1, "help": 1}},
                {"label": "说明自己也满着", "result": "讲清手头床位，不便再分摊，各守各的。", "delta": {"mood": -1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"alone": 1}}
             ]},
            {"id": "n4", "type": "fault", "period": "late_night", "time": "01:30",
             "cause": "一份护理记录或输液核对出了小纰漏，得赶紧补上。",
             "options": [
                {"label": "当场核对更正", "result": "翻出医嘱核对，把记录补正，跟搭班交代一声。", "delta": {"mood": -2, "health": -1, "hours": 0.3, "income": -3, "units": 0}, "axis": {"rush": 1}},
                {"label": "自己先复查一遍", "result": "靠随车记录和病历先复查，能改的自己改过来。", "delta": {"mood": -2, "health": -1, "hours": 0.2, "income": -2, "units": 0}, "axis": {"alone": 1}},
                {"label": "先盯紧患者", "result": "先把床位患者看好，记录事后再补正。", "delta": {"mood": -3, "health": -2, "hours": 0, "income": -2, "units": 0}, "axis": {"alone": 1, "run": 1}}
             ]},
            {"id": "n5", "type": "health", "period": "noon", "time": "04:40",
             "cause": "后半夜腰酸、眼睛发涩，还撑得住，但状态往下掉。",
             "options": [
                {"label": "咬牙接着守", "result": "硬撑着巡房盯床，身体又往下掉一截。", "delta": {"mood": -2, "health": -6, "hours": 0, "income": 0, "units": 1}, "axis": {"alone": 1, "run": 1}},
                {"label": "站着活动缓一阵", "result": "在走廊走两步，揉了揉腰腿，缓过来再盯。", "delta": {"mood": 1, "health": 2, "hours": 0, "income": 0, "units": -1}, "axis": {"rest": 1}},
                {"label": "跟搭班说减巡", "result": "说明身体情况，错开一点巡房节奏。", "delta": {"mood": 0, "health": 1, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "help": 1}}
             ]},
            {"id": "n6", "type": "family", "period": "morning_peak", "time": "07:30",
             "cause": "家里来电，孩子/老人有点事，等你白天回去一趟。",
             "options": [
                {"label": "先值完这班", "result": "挂了电话继续交接，心里一直惦记着家里。", "delta": {"mood": -3, "health": -1, "hours": 0, "income": 0, "units": 0}, "axis": {"alone": 1, "run": 1}},
                {"label": "请家人先照看", "result": "电话里交代清楚，请家人先顶着，睡醒再联系。", "delta": {"mood": -1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "help": 1}},
                {"label": "交完班就回去", "result": "下夜班直接回家处理，白天少补一觉。", "delta": {"mood": 1, "health": 0, "hours": -1, "income": 0, "units": -1}, "axis": {"rest": 1, "help": 1}}
             ]},
            {"id": "n7", "type": "pressure", "period": "evening_peak", "time": "20:50",
             "cause": "护士长叮嘱夜里盯紧床位周转和监护记录，别出疏漏。",
             "options": [
                {"label": "跟着盯紧", "result": "把心思压在巡房和记录上，身体透支一截。", "delta": {"mood": -2, "health": -5, "hours": 1.5, "income": 0, "units": 2}, "axis": {"run": 1, "rush": 1}},
                {"label": "按自己节奏守", "result": "不被催促推着走，巡房节奏稳住就收。", "delta": {"mood": 0, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "沟通说明状态", "result": "把今晚床位情况说清，不硬扛着盯。", "delta": {"mood": 1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1}}
             ]},
            {"id": "n8", "type": "rule", "period": "noon", "time": "03:10",
             "cause": "为省一步，有个护理操作可以图省事绕开规范流程。",
             "options": [
                {"label": "守规走流程", "result": "按规范一步步来，慢几分钟，心里踏实。", "delta": {"mood": 1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "rest": 1}},
                {"label": "图省事跳过", "result": "省了一步也冒了险，人提心吊胆。", "delta": {"mood": -1, "health": -2, "hours": 0, "income": 2, "units": 0}, "axis": {"rush": 1, "alone": 1}},
                {"label": "看情况再操作", "result": "挑稳妥的方式走流程，自己心里有数。", "delta": {"mood": 0, "health": -1, "hours": 0, "income": 1, "units": 0}, "axis": {"alone": 1}}
             ]},
            {"id": "n9", "type": "leisure", "period": "afternoon_low", "time": "02:00",
             "cause": "后半夜难得安静，这一阵空档怎么安排？",
             "options": [
                {"label": "护士站坐会儿", "result": "坐下歇口气，缓过精神再巡房。", "delta": {"mood": 4, "health": 3, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "多巡两趟房", "result": "多走几趟查看床位，人也更累，心里更稳。", "delta": {"mood": -1, "health": -3, "hours": 0.7, "income": 0, "units": 1}, "axis": {"run": 1}},
                {"label": "守在站里等铃", "result": "守着护士站，等呼叫铃或医嘱。", "delta": {"mood": 1, "health": -1, "hours": 0.5, "income": 0, "units": 1}, "axis": {"run": 0.5}}
             ]},
            {"id": "n10", "type": "overtime", "period": "night", "time": "06:30",
             "cause": "天色渐亮，要不要等白班交接完再走，延后一段？",
             "options": [
                {"label": "按时交班就走", "result": "按计划交接，不再硬撑着守。", "delta": {"mood": 0, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "留下帮交接，记作调休", "result": "多盯一阵帮白班理顺床位，这段记作调休、不另发现金，身体透支。", "delta": {"mood": -2, "health": -5, "hours": 1.5, "income": 0, "units": 2}, "axis": {"run": 1}},
                {"label": "留下帮交接，申请计发", "result": "多盯一阵帮白班理顺床位，这段按加班计发（1.5 倍时薪），身体透支。", "delta": {"mood": -2, "health": -5, "hours": 1.5, "income": 0, "units": 2, "otPay": True}, "axis": {"run": 1}}
             ]},
            {"id": "n11", "type": "rest", "period": "afternoon_low", "time": "01:10",
             "cause": "空档里护士站能坐，这段要不要歇口气？",
             "options": [
                {"label": "坐下眯二十分钟", "result": "在椅子上靠了会儿，精神回过来一截，腰腿也松了松。", "delta": {"mood": 2, "health": 2, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1, "alone": 1}},
                {"label": "去走廊接杯水", "result": "走动接杯水，和搭班歇了口气。", "delta": {"mood": 1, "health": 1, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "不歇接着盯", "result": "守着护士站不敢松，眼睛又发涩一截。", "delta": {"mood": -1, "health": -2, "hours": 0, "income": 0, "units": 0}, "axis": {"run": 1, "alone": 1}}
             ]},
            {"id": "n12", "type": "leisure", "period": "night", "time": "08:00",
             "cause": "下夜班回到住处，天大亮，这一天白天怎么补？",
             "options": [
                {"label": "拉帘补觉", "result": "拉上遮光帘躺下，把夜班的乏睡回来。", "delta": {"mood": 2, "health": 2, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "吃完早点再睡", "result": "先垫口早饭，吃完洗漱躺下，睡得晚一点。", "delta": {"mood": 1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"alone": 1}},
                {"label": "惦记家里的事", "result": "合计白天回去处理什么，心里挂着事，躺得稍晚。", "delta": {"mood": -1, "health": -1, "hours": 0, "income": 0, "units": 0}, "axis": {"run": 1}}
             ]}
        ]
    },
    # ==================== 13. 主治医师（固定薪·医疗专业技术·值班轮换） ====================
    {
        "id": "attending_doctor",
        "name": "主治医师",
        "cat": "2-07",
        "pay": {"model": "salary", "unitName": "人次", "baseMonthly": 18000, "workDays": 21.75,
                "baseHours": 9.5, "baseUnits": 12, "baseIncome": 828},
        "persona": [
            {"role": "主治医师 · 男 · 35 岁 · 广州", "sub": "硕士 · 已婚 · 一个学龄前子女 · 与家人同住",
             "tags": [["stat", "统计：性别/年龄/区域/学历/行业"], ["prob", "概率：婚姻/子女"], ["scene", "情景：查房/门诊/事件"]]},
            {"role": "主治医师 · 女 · 41 岁 · 长沙", "sub": "本科 · 已婚 · 两个孩子 · 租房通勤",
             "tags": [["stat", "统计：性别/年龄/区域/学历"], ["prob", "概率：婚姻/子女"], ["scene", "情景：查房/门诊/事件"]]}
        ],
        "baseline": {
            "health": 66, "mood": 65, "hours": 9.5, "income": 828, "units": 12, "deliver": "查房/接诊 12 人次",
            "subHealth": "久站久坐，嗓子和腰偏累", "subMood": "解决病情有成就感，家属误解也烦",
            "incomeSub": "日底薪约 ¥828（月薪按日折算）+ 值班", "hoursSub": "在岗时长含查房与门诊", "deliverSub": "查房/接诊 12 人次",
            "ordersJ": "人次中位", "hoursJ": "长于标准坐班", "incomeJ": "专业技术高位区间", "deliverJ": "处置平稳",
            "conclude": "在岗约 9.5 小时，查房接诊处于中位；收入以较高基薪为主，当天查房、门诊、沟通连轴，偶有值班。",
            "eval": "一天大半在病房、诊室和沟通之间，病情变化、家属询问、病历记录不断；收入在专业技术岗里偏上，靠资历和长工时换取。"
        },
        "profile": {
            "workForm": "病房门诊", "coopDensity": "高", "coopForm": "医护协作与交班", "lunch": "值班室/医院食堂",
            "pressure": "病情变化与排床", "social": "患者、家属、护士同事", "bodyLoad": "久站久坐"
        },
        "voices": {
            "help": {"name": "肯搭把手的医生", "sentence": "同事忙不过来，你帮忙看一份病例、顶一段查房，医护之间互相补位。", "soul": "你替同事看的这份病例，哪天危重患者上来谁来陪你一起守？", "line": "同事忙不过来你帮忙看一份病例、顶一段查房，{units} 人次里有一份是替团队分担的；病房里的人情，交班时才记得。"},
            "talk": {"name": "先把病情讲清的人", "sentence": "家属有疑虑，你先把病情和方案讲明白，把对立换成理解。", "soul": "今天这份信任，是耐心磨出来的，还是病情本来就清楚？", "line": "家属有疑虑你先把病情和方案讲明白，{units} 人次是这样一句句沟通下来的，没有只顾开单。"},
            "run": {"name": "赶着查房走的人", "sentence": "你把进度压在查房和门诊上，一波接一波往前处理。", "soul": "多看的这几位患者，是真被接住了，还是只赶在了交班前？", "line": "今天在岗 {hours} 小时、处理 {units} 人次，进度压在查房和门诊上，一波接一波往前赶。"},
            "rest": {"name": "守得住也歇得住的人", "sentence": "间隙你肯在值班室缓一缓，没把连轴转当成标配。", "soul": "这片刻歇着，是摸鱼，还是嗓子和腰在提醒你？", "line": "间隙你肯在值班室缓一缓，{units} 人次没有硬扛满，状态还收得住。"},
            "neutral": {"name": "稳稳看完一天的医生", "sentence": "按流程把今天的查房和接诊处理完，不急不躁。", "soul": "经你手看过的这些患者，多久以后还会想起这一天？", "line": "按流程看完今天 {units} 人次，不急不躁，和医院里多数主治的一天差不多。"}
        },
        "events": {
            "pool": {
                "action": ["查房听诊", "记录医嘱", "查看检验报告", "和家属沟通病情", "门诊接诊", "整理病历"],
                "place": ["病房走廊", "诊室", "护士站", "值班室", "门诊大厅", "病历室"],
                "env": ["室内恒温", "医院有点嘈杂", "窗外天擦黑", "走廊人来人往", "灯光一直亮着", "空气里有消毒水味"],
                "body": ["嗓子发干", "腰有点僵", "精神尚可", "脚有点胀", "脑子清楚"],
                "pos": ["患者症状缓解", "家属当面道谢", "查房一次顺畅", "病历按时归档", "同事帮着核对", "排床协调顺利"],
                "neg": ["家属语气不好", "检验结果反复", "病历堆成山", "久站腰酸", "临时加接诊", "医嘱需更正"]
            },
            "slots": {
                "wake": [
                    {"tpl": "早起赶通勤，到科室先换好白大褂。", "polarity": "neutral"},
                    {"tpl": "楼下买了杯温水，边走边看夜间交班记录。", "polarity": "neutral"},
                    {"tpl": "{pos}", "polarity": "pos"},
                    {"tpl": "到科室先{action}，扫了眼今天的床位和门诊。", "polarity": "neutral"},
                    {"tpl": "手机弹出天气，{env}。", "polarity": "neutral"},
                    {"tpl": "昨晚值了晚班，坐下还发懵，先灌了口水。", "polarity": "neg", "delta": {"health": -2}}
                ],
                "morning_peak": [
                    {"tpl": "交班会上同步夜班情况，领了今天的床位。", "polarity": "neutral"},
                    {"tpl": "先去病房查房，挨个看术后和复诊患者。", "polarity": "neutral"},
                    {"tpl": "{place}，你{action}。", "polarity": "neutral"},
                    {"tpl": "护士过来交代一位患者的夜间变化。", "polarity": "neutral"},
                    {"tpl": "门诊加号一位，号源又紧了点。", "polarity": "neg"},
                    {"tpl": "{pos}", "polarity": "pos"}
                ],
                "forenoon": [
                    {"tpl": "门诊接诊，询问病史、查看检查结果。", "polarity": "neutral"},
                    {"tpl": "回病房查看术后患者的伤口和指标。", "polarity": "neutral"},
                    {"tpl": "{place}，你{action}。", "polarity": "neutral"},
                    {"tpl": "检验报告有波动，得再看一遍指标。", "polarity": "neutral"},
                    {"tpl": "{pos}", "polarity": "pos"},
                    {"tpl": "病历记录堆过来，要赶在交班前提齐。", "polarity": "neg"}
                ],
                "noon": [
                    {"tpl": "食堂或值班室扒两口饭，歇了会儿。", "polarity": "neutral"},
                    {"tpl": "没顾上午休，又被叫去看一位患者。", "polarity": "neg"},
                    {"tpl": "回了几条家属消息，安抚了下情绪。", "polarity": "neutral"},
                    {"tpl": "{pos}", "polarity": "pos"},
                    {"tpl": "把上午没写完的病历先理齐。", "polarity": "neutral"},
                    {"tpl": "午饭偏咸，喝了点水。", "polarity": "neutral"}
                ],
                "afternoon_low": [
                    {"tpl": "下午查房，根据指标调整医嘱。", "polarity": "neutral"},
                    {"tpl": "同事请帮忙看一份病例记录。", "polarity": "neutral"},
                    {"tpl": "{place}，你{action}。", "polarity": "neutral"},
                    {"tpl": "家属拉着问了很久预后和费用。", "polarity": "neutral"},
                    {"tpl": "{pos}", "polarity": "pos"},
                    {"tpl": "一位患者指标反复，得盯着复查。", "polarity": "neg"}
                ],
                "evening_peak": [
                    {"tpl": "下班前汇总今日床位变化，更新病历。", "polarity": "neutral"},
                    {"tpl": "护士来核对今晚的用药和排床。", "polarity": "neutral"},
                    {"tpl": "{pos}", "polarity": "pos"},
                    {"tpl": "门诊又拖到下班，号还没看完。", "polarity": "neg"},
                    {"tpl": "发现一份病历记录需要补正核对。", "polarity": "neutral"},
                    {"tpl": "久坐一天，腰和嗓子发僵。", "polarity": "neg", "delta": {"health": -1}}
                ],
                "evening": [
                    {"tpl": "留下来把今日病历和交班记录写完。", "polarity": "neutral"},
                    {"tpl": "对着检验报告再核对一遍医嘱。", "polarity": "neutral"},
                    {"tpl": "和值班同事交接今晚要留意的患者。", "polarity": "neutral"},
                    {"tpl": "手上还有份记录，再补一段。", "polarity": "neutral"},
                    {"tpl": "把明天要跟的复查记到备忘。", "polarity": "neutral"},
                    {"tpl": "{env}，裹了裹外套。", "polarity": "neutral"}
                ],
                "night": [
                    {"tpl": "看了眼待办，把明天要查的患者记下。", "polarity": "neutral"},
                    {"tpl": "对屏一天，腰发僵，活动了下。", "polarity": "neg", "delta": {"health": -2}},
                    {"tpl": "到家放下包，松了口气。", "polarity": "neutral", "ctx": "life"},
                    {"tpl": "做饭或点了份外卖，慢慢吃。", "polarity": "neutral", "ctx": "life"},
                    {"tpl": "给家里回了条消息，说已到家。", "polarity": "neutral", "ctx": "life"}
                ],
                "bedtime": [
                    {"tpl": "洗漱完躺下，脑子里还过了过明天的查房。", "polarity": "neutral"},
                    {"tpl": "刷了会儿医疗科普，眼皮慢慢沉下来。", "polarity": "neutral"},
                    {"tpl": "想起白天一位指标不稳的患者，心里记挂着。", "polarity": "neg"},
                    {"tpl": "和家人聊了两句家常。", "polarity": "pos"},
                    {"tpl": "定好闹钟，关灯躺下。", "polarity": "neutral"}
                ],
                "off": [
                    {"stage": "commute", "t": "换下白大褂，顺着病房走廊往外走，夜班的灯亮着。"},
                    {"stage": "commute", "t": "路边小店吃了碗热面，胃里暖过来。"},
                    {"stage": "home", "t": "回到住处，把工牌和钥匙放好。"},
                    {"stage": "home", "t": "到家放下包，先歇一会儿。"},
                    {"stage": "home", "t": "做饭或点了份外卖，慢慢吃。"},
                    {"stage": "home", "t": "冲掉一天的疲惫，坐下缓了一会儿。"},
                    {"stage": "bed", "t": "给家里报了声平安，躺下揉了揉发酸的腰。"},
                    {"stage": "bed", "t": "洗完澡定好闹钟，把明天要查的患者列好。"}
                ]
            }
        },
        "mod": [
            {"tpl": "患者症状缓解，心里踏实一截。", "polarity": "pos", "cause": False, "mood": 5, "health": 0, "level": "scene"},
            {"tpl": "家属当面道谢，关系缓和。", "polarity": "pos", "cause": False, "mood": 4, "health": 0, "level": "scene"},
            {"tpl": "查房一次顺畅，节奏从容。", "polarity": "pos", "cause": False, "mood": 3, "health": 1, "level": "scene"},
            {"tpl": "病历按时归档，没拖到交班。", "polarity": "pos", "cause": False, "mood": 3, "health": 0, "level": "scene"},
            {"tpl": "同事帮着核对医嘱，少绕一趟。", "polarity": "pos", "cause": False, "mood": 2, "health": 0, "level": "scene"},
            {"tpl": "家属语气不好，解释了半天。", "polarity": "neg", "cause": True, "mood": -5, "health": 0, "level": "scene"},
            {"tpl": "检验结果反复，得反复盯指标。", "polarity": "neg", "cause": True, "mood": -4, "health": -1, "level": "scene"},
            {"tpl": "病历堆成山，理不清。", "polarity": "neg", "cause": True, "mood": -3, "health": 0, "level": "scene"},
            {"tpl": "久站久坐，腰和嗓子发僵。", "polarity": "neg", "cause": True, "mood": 0, "health": -3, "level": "scene"},
            {"tpl": "临时加接诊，计划被打乱。", "polarity": "neg", "cause": True, "mood": -3, "health": -1, "level": "scene"},
            {"tpl": "顺手整理了今日病历和医嘱清单。", "polarity": "neutral", "cause": False, "mood": 0, "health": 0, "level": "scene"},
            {"tpl": "记下了今天的复查和床位变化。", "polarity": "neutral", "cause": False, "mood": 0, "health": 0, "level": "scene"},
            {"tpl": "和护士交换了一份患者的夜间情况。", "polarity": "neutral", "cause": False, "mood": 0, "health": 0, "level": "scene"},
            {"tpl": "一处医嘱需更正，退回补记。", "polarity": "neg", "cause": True, "mood": -2, "health": 0, "income": -3, "level": "scene"}
        ],
        "decisions": [
            {"id": "a1", "type": "task_conflict", "period": "noon", "time": "11:40",
             "cause": "一位术后观察、一位复诊待开单，两件事都要上午处理，时间挤在一起。",
             "options": [
                {"label": "先看术后观察", "result": "先盯术后指标，复诊开单顺延到下午。", "delta": {"mood": -3, "health": -2, "hours": 0, "income": 0, "units": 1}, "axis": {"rush": 1}},
                {"label": "两位都按顺序看", "result": "一件件来，临交都有点紧。", "delta": {"mood": -5, "health": -2, "hours": 0.3, "income": 0, "units": 0}, "axis": {"alone": 1}},
                {"label": "请值班同事分担", "result": "请同事分担一部分复诊，两件一起压住。", "delta": {"mood": 1, "health": 0, "hours": 0, "income": 0, "units": 1}, "axis": {"talk": 1, "help": 1}}
             ]},
            {"id": "a2", "type": "customer", "period": "noon", "time": "12:10",
             "cause": "一位家属对病情或费用有疑虑，语气较急。",
             "options": [
                {"label": "耐心解释病情方案", "result": "把病情和下一步讲明白，家属缓和下来。", "delta": {"mood": 2, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "help": 1}},
                {"label": "请上级医师接手", "result": "请上级或会诊医师接手，自己先顾手头床位。", "delta": {"mood": -1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1}},
                {"label": "按规定回应", "result": "照规矩回应，不多解释，继续手头事。", "delta": {"mood": -3, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"alone": 1}}
             ]},
            {"id": "a3", "type": "coop", "period": "afternoon_low", "time": "15:00",
             "cause": "同事忙不过来，请你帮带看一份病例。",
             "options": [
                {"label": "帮着看一份", "result": "替他分担一份，对方记下人情，自己多忙一阵。", "delta": {"mood": 5, "health": -1, "hours": 0.4, "income": 0, "units": 1}, "axis": {"help": 1}},
                {"label": "先顾自己床位", "result": "手上患者还没看完，先保自己这片。", "delta": {"mood": -1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"alone": 1}},
                {"label": "教他核对流程", "result": "把核对要点告诉他，让他自己处理。", "delta": {"mood": 1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1}}
             ]},
            {"id": "a4", "type": "fault", "period": "evening_peak", "time": "17:30",
             "cause": "发现一份病历记录或医嘱需补正，要翻找核对。",
             "options": [
                {"label": "当天补正归档", "result": "翻找核对后更正，晚走一小段。", "delta": {"mood": -2, "health": -1, "hours": 0.5, "income": 0, "units": 0}, "axis": {"rush": 1}},
                {"label": "请上级一起核", "result": "上报情况，一起核对处理。", "delta": {"mood": -2, "health": 0, "hours": 0.3, "income": 0, "units": 0}, "axis": {"talk": 1}},
                {"label": "先记下改天补", "result": "问题先记下，明天再处理，心里记着。", "delta": {"mood": -3, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"alone": 1}}
             ]},
            {"id": "a5", "type": "health", "period": "forenoon", "time": "10:30",
             "cause": "一早嗓子或腰不舒服，还撑得住，但状态往下掉。",
             "options": [
                {"label": "硬撑到交班", "result": "带病在岗，硬盯患者，身体又往下掉一截。", "delta": {"mood": -2, "health": -5, "hours": 0, "income": 0, "units": 0}, "axis": {"alone": 1, "run": 1}},
                {"label": "起身活动喝水", "result": "起来活动一下，少看几位。", "delta": {"mood": 1, "health": 2, "hours": 0, "income": 0, "units": -1}, "axis": {"rest": 1}},
                {"label": "向上级报备缓一缓", "result": "说明情况，安排轻一点的工作。", "delta": {"mood": 0, "health": 1, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "help": 1}}
             ]},
            {"id": "a6", "type": "family", "period": "morning_peak", "time": "08:50",
             "cause": "家里来电，老人或孩子有点事，需要你多惦记。",
             "options": [
                {"label": "先上完班再联系", "result": "挂了电话继续忙，心里一直惦记着家里。", "delta": {"mood": -3, "health": -1, "hours": 0, "income": 0, "units": 0}, "axis": {"alone": 1, "run": 1}},
                {"label": "请家人先照看", "result": "电话里交代清楚，请家人先顶着，晚点再联系。", "delta": {"mood": -1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "help": 1}},
                {"label": "请假回去处理", "result": "请假离岗，少上一段班，患者顺延交接。", "delta": {"mood": 1, "health": 0, "hours": -2, "income": -20, "units": -2}, "axis": {"rest": 1, "help": 1}}
             ]},
            {"id": "a7", "type": "pressure", "period": "evening_peak", "time": "17:20",
             "cause": "今晚要值一段班、把病历写完，明天交班要用。",
             "options": [
                {"label": "留下来写完值班", "result": "加班收尾，身体透支一截。", "delta": {"mood": -2, "health": -4, "hours": 2.0, "income": 0, "units": 2}, "axis": {"run": 1, "rush": 1}},
                {"label": "按自己节奏交", "result": "不被催促推着走，能交多少交多少。", "delta": {"mood": 0, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "沟通分部分担", "result": "说明进度，请协调人手分担。", "delta": {"mood": 1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1}}
             ]},
            {"id": "a8", "type": "rule", "period": "forenoon", "time": "10:10",
             "cause": "为省事，病历可以先开后补，检查记录可以简化。",
             "options": [
                {"label": "守规按流程", "result": "按流程办理记录，慢一点，心里踏实。", "delta": {"mood": 1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "rest": 1}},
                {"label": "先办后补手续", "result": "省了手续，也埋了病历不清的隐患。", "delta": {"mood": -1, "health": -1, "hours": 0, "income": 2, "units": 0}, "axis": {"rush": 1, "alone": 1}},
                {"label": "不违规前提下从简", "result": "在守规矩的范围内把记录简化。", "delta": {"mood": 0, "health": 0, "hours": 0, "income": 1, "units": 0}, "axis": {"alone": 1}}
             ]},
            {"id": "a9", "type": "leisure", "period": "noon", "time": "12:40",
             "cause": "午休这段时间怎么安排？",
             "options": [
                {"label": "值班室歇会儿", "result": "闭目养神，腰背松下来。", "delta": {"mood": 4, "health": 3, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "提前备下午查房", "result": "多整理下午患者情况，坐得更久。", "delta": {"mood": -1, "health": -2, "hours": 0.5, "income": 0, "units": 1}, "axis": {"run": 1}},
                {"label": "下楼走走", "result": "出去透透气，活动一下。", "delta": {"mood": 3, "health": 2, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}}
             ]},
            {"id": "a10", "type": "overtime", "period": "evening", "time": "18:00",
             "cause": "手头还有尾事，要不要留下来加班？",
             "options": [
                {"label": "到点下班", "result": "按点走人，明天再收尾。", "delta": {"mood": 0, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "留下加班，记作调休", "result": "尾事赶完，这段工时记作调休、不另发现金，身体更累。", "delta": {"mood": -2, "health": -4, "hours": 2.0, "income": 0, "units": 2}, "axis": {"run": 1}},
                {"label": "留下加班，申请计发", "result": "尾事赶完，这段按加班计发（1.5 倍时薪），身体更累。", "delta": {"mood": -2, "health": -4, "hours": 2.0, "income": 0, "units": 2, "otPay": True}, "axis": {"run": 1}}
             ]},
            {"id": "a11", "type": "rest", "period": "noon", "time": "12:50",
             "cause": "午休这一阵，值班室和走廊都空着，你怎么歇？",
             "options": [
                {"label": "值班室眯一会儿", "result": "闭目养神，嗓子和腰松下来一截。", "delta": {"mood": 2, "health": 2, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "走廊站着透气", "result": "出去接杯水、走两步，肩颈活动开。", "delta": {"mood": 1, "health": 1, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "不歇接着写病历", "result": "赶着把病历清完，久坐又紧了一截。", "delta": {"mood": -1, "health": -2, "hours": 0, "income": 0, "units": 1}, "axis": {"run": 1, "alone": 1}}
             ]},
            {"id": "a12", "type": "leisure", "period": "night", "time": "21:30",
             "cause": "离开医院，楼道已经安静，这一晚怎么安排？",
             "options": [
                {"label": "回家吃饭早点休息", "result": "到家简单做点吃的，收拾完躺下，脑子松下来。", "delta": {"mood": 2, "health": 2, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "约同行小聚", "result": "跟同事出去吃了顿、聊了聊，心情舒展。", "delta": {"mood": 1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "help": 1}},
                {"label": "回去理明天病例", "result": "回家又翻了翻没看完的病例，心里记着待办。", "delta": {"mood": -1, "health": -1, "hours": 0, "income": 0, "units": 0}, "axis": {"run": 1}}
             ]}
        ]
    },
    # ==================== 14. 律师（抽成·法律专业技术·案件节点驱动） ====================
    {
        "id": "lawyer",
        "name": "律师",
        "cat": "2-05",
        "pay": {"model": "commission", "unitName": "件", "gross": 900, "commissionRate": 0.35,
                "rental": 0, "energy": 0, "baseUnits": 8, "baseHours": 9.5, "baseIncome": 585},
        "persona": [
            {"role": "律师 · 男 · 32 岁 · 深圳", "sub": "本科 · 已婚 · 一个学龄前子女 · 租房通勤",
             "tags": [["stat", "统计：性别/年龄/区域/学历/行业"], ["prob", "概率：婚姻/子女"], ["scene", "情景：卷宗/开庭/事件"]]},
            {"role": "律师 · 女 · 38 岁 · 武汉", "sub": "硕士 · 已婚 · 两个孩子 · 与家人同住",
             "tags": [["stat", "统计：性别/年龄/区域/学历"], ["prob", "概率：婚姻/子女"], ["scene", "情景：卷宗/开庭/事件"]]}
        ],
        "baseline": {
            "health": 67, "mood": 64, "hours": 9.5, "income": 585, "units": 8, "deliver": "代理/咨询 8 件",
            "subHealth": "久坐对卷，颈椎和眼睛偏累", "subMood": "争取到结果有成就感，当事人误解也烦",
            "incomeSub": "案源抽成扣律所成本后折算", "hoursSub": "在岗时长含会见与出庭", "deliverSub": "代理/咨询 8 件",
            "ordersJ": "件数中位", "hoursJ": "长于标准坐班", "incomeJ": "专业技术高位区间", "deliverJ": "进展平稳",
            "conclude": "在岗约 9.5 小时，案件咨询处于中位；收入按案源浮动，当天阅卷、会见、写材料连轴，临近节点偏紧。",
            "eval": "一天大半在卷宗、会见和沟通之间，举证、节点、当事人预期不断；收入在专业技术岗里偏上，随案源和案件结果浮动。"
        },
        "profile": {
            "workForm": "律所办公", "coopDensity": "中", "coopForm": "案件协作与对接", "lunch": "律所楼下餐馆",
            "pressure": "举证期限与开庭节点", "social": "当事人、同事、法务", "bodyLoad": "久坐对卷"
        },
        "voices": {
            "help": {"name": "肯搭把手的律师", "sentence": "同事卡在卷宗上，你帮忙看一份材料、理一份举证，大家互相补位。", "soul": "你替同事看的这份案卷，哪天开庭缺一份材料谁来陪你一起补？", "line": "同事卡在卷宗上你帮忙看一份材料、理一份举证，{units} 件里有一份是帮团队分担的；案卷上的人情，开庭前才记得。"},
            "talk": {"name": "先把预期对齐的人", "sentence": "当事人有疑虑，你先把案情和风险讲明白，把对立换成理解。", "soul": "今天这份信任，是耐心磨出来的，还是案情本来就清楚？", "line": "当事人有疑虑你先把案情和风险讲明白，{units} 件是这样一句句沟通下来的，没有只顾接案。"},
            "run": {"name": "赶着节点走的人", "sentence": "你把进度压在举证期限和开庭准备上，一件接一件往前推。", "soul": "赶出来的这些材料，是真守住了当事人，还是只赶在了期限前？", "line": "今天在岗 {hours} 小时、处理 {units} 件，进度压在期限和开庭准备上，一件接一件往前赶。"},
            "rest": {"name": "看得住卷也歇得住的人", "sentence": "间隙你肯离开工位缓一缓，没把连轴转当成标配。", "soul": "这片刻歇着，是摸鱼，还是颈椎在求你别再硬顶？", "line": "间隙你肯离开工位缓一缓，{units} 件没有硬扛满，状态还收得住。"},
            "neutral": {"name": "稳稳看完一天的律师", "sentence": "按流程把今天的案卷和咨询处理完，不急不躁。", "soul": "经你手代理的这些案子，判决之后还有多少人记得这一天？", "line": "按流程看完今天 {units} 件，不急不躁，和律所里多数律师的一天差不多。"}
        },
        "events": {
            "pool": {
                "action": ["阅卷摘录", "撰写诉状", "会见当事人", "核对证据清单", "查阅法条", "整理开庭材料"],
                "place": ["律所办公室", "会见室", "法院走廊", "会议室", "档案室", "楼下餐馆"],
                "env": ["室内安静", "空调适宜", "窗外天擦黑", "走廊有人经过", "办公室灯亮着", "卷宗堆了几摞"],
                "body": ["眼睛发干", "颈椎发僵", "精神尚可", "肩膀发酸", "脑子清楚"],
                "pos": ["证据链理顺", "当事人道谢", "材料一次通过", "同事帮着核对", "举证期限宽裕", "开庭安排顺利"],
                "neg": ["当事人语气急", "材料反复补", "卷宗堆成山", "久坐腰酸", "临时加咨询", "笔录需更正"]
            },
            "slots": {
                "wake": [
                    {"tpl": "早起赶通勤，到律所先开电脑整理待办。", "polarity": "neutral"},
                    {"tpl": "楼下买了杯咖啡，边走边看昨夜当事人留言。", "polarity": "neutral"},
                    {"tpl": "{pos}", "polarity": "pos"},
                    {"tpl": "到工位先{action}，扫了眼今天的期限和开庭。", "polarity": "neutral"},
                    {"tpl": "手机弹出天气，{env}。", "polarity": "neutral"},
                    {"tpl": "昨晚写材料到挺晚，坐下还发懵，先灌了口水。", "polarity": "neg", "delta": {"health": -2}}
                ],
                "morning_peak": [
                    {"tpl": "例会同步在手案件进度，领了今天的材料。", "polarity": "neutral"},
                    {"tpl": "先去会见室和当事人核对案情。", "polarity": "neutral"},
                    {"tpl": "{place}，你{action}。", "polarity": "neutral"},
                    {"tpl": "同事过来商量一份举证思路。", "polarity": "neutral"},
                    {"tpl": "一份材料期限临近，得先排顺序。", "polarity": "neg"},
                    {"tpl": "{pos}", "polarity": "pos"}
                ],
                "forenoon": [
                    {"tpl": "阅卷摘录要点，整理证据时间线。", "polarity": "neutral"},
                    {"tpl": "回工位撰写诉状和代理意见。", "polarity": "neutral"},
                    {"tpl": "{place}，你{action}。", "polarity": "neutral"},
                    {"tpl": "法条要再核对一遍，怕引用不准。", "polarity": "neutral"},
                    {"tpl": "{pos}", "polarity": "pos"},
                    {"tpl": "当事人又补来一份材料，卷宗要重新理。", "polarity": "neg"}
                ],
                "noon": [
                    {"tpl": "楼下餐馆吃饭，和邻桌同事聊了聊案件思路。", "polarity": "neutral"},
                    {"tpl": "回工位歇了会儿，{body}。", "polarity": "neutral"},
                    {"tpl": "没顾上午休，又被叫去见一位当事人。", "polarity": "neg"},
                    {"tpl": "{pos}", "polarity": "pos"},
                    {"tpl": "回了几条当事人消息，安抚了下预期。", "polarity": "neutral"},
                    {"tpl": "把上午没写完的材料先理齐。", "polarity": "neutral"}
                ],
                "afternoon_low": [
                    {"tpl": "按反馈调整代理意见，改了一版材料。", "polarity": "neutral"},
                    {"tpl": "接到法院/法务沟通通知，记了下对接人。", "polarity": "neutral"},
                    {"tpl": "{place}，你{action}。", "polarity": "neutral"},
                    {"tpl": "同事卡住，拉你帮忙一起看份卷宗。", "polarity": "neutral"},
                    {"tpl": "{pos}", "polarity": "pos"},
                    {"tpl": "一份证据对不上，得再找笔录核对。", "polarity": "neg"}
                ],
                "evening_peak": [
                    {"tpl": "下班前汇总今日案件进展，更新卷宗。", "polarity": "neutral"},
                    {"tpl": "同事来请教一段抗辩思路。", "polarity": "neutral"},
                    {"tpl": "{pos}", "polarity": "pos"},
                    {"tpl": "明早开庭，材料还没备齐。", "polarity": "neg"},
                    {"tpl": "发现一份笔录记录需要补正核对。", "polarity": "neutral"},
                    {"tpl": "久坐一天，颈椎和眼睛发僵。", "polarity": "neg", "delta": {"health": -1}}
                ],
                "evening": [
                    {"tpl": "留下来把明天开庭的材料再过一遍。", "polarity": "neutral"},
                    {"tpl": "对着证据清单再核对一遍日期和份数。", "polarity": "neutral"},
                    {"tpl": "和同事交换了一份案件的举证思路。", "polarity": "neutral"},
                    {"tpl": "手上还有份材料，再补一段。", "polarity": "neutral"},
                    {"tpl": "把明天要跟的开庭记到备忘。", "polarity": "neutral"},
                    {"tpl": "{env}，裹了裹外套。", "polarity": "neutral"}
                ],
                "night": [
                    {"tpl": "看了眼待办，把明天要理的案卷记下。", "polarity": "neutral"},
                    {"tpl": "对卷一天，颈椎发僵，活动了下。", "polarity": "neg", "delta": {"health": -2}},
                    {"tpl": "到家放下包，松了口气。", "polarity": "neutral", "ctx": "life"},
                    {"tpl": "做饭或点了份外卖，慢慢吃。", "polarity": "neutral", "ctx": "life"},
                    {"tpl": "给家里回了条消息，说已到家。", "polarity": "neutral", "ctx": "life"}
                ],
                "bedtime": [
                    {"tpl": "洗漱完躺下，脑子里还过了过明天的开庭。", "polarity": "neutral"},
                    {"tpl": "刷了会儿法律资讯，眼皮慢慢沉下来。", "polarity": "neutral"},
                    {"tpl": "想起白天一份对不上的证据，心里记挂着。", "polarity": "neg"},
                    {"tpl": "和家人聊了两句家常。", "polarity": "pos"},
                    {"tpl": "定好闹钟，关灯躺下。", "polarity": "neutral"}
                ],
                "off": [
                    {"stage": "commute", "t": "合上电脑，顺着律所走廊往外走，办公室灯慢慢熄了。"},
                    {"stage": "commute", "t": "路边小店吃了碗热面，胃里暖过来。"},
                    {"stage": "home", "t": "回到住处，把电脑包和工牌挂好。"},
                    {"stage": "home", "t": "到家放下包，先歇一会儿。"},
                    {"stage": "home", "t": "做饭或点了份外卖，慢慢吃。"},
                    {"stage": "home", "t": "冲掉一天的疲惫，坐下缓了一会儿。"},
                    {"stage": "bed", "t": "给家里报了声平安，躺下揉了揉发酸的脖子。"},
                    {"stage": "bed", "t": "洗完澡定好闹钟，把明天要带的案卷列好。"}
                ]
            }
        },
        "mod": [
            {"tpl": "证据链理顺，心里踏实一截。", "polarity": "pos", "cause": False, "mood": 5, "health": 0, "level": "scene"},
            {"tpl": "当事人道谢，关系缓和。", "polarity": "pos", "cause": False, "mood": 4, "health": 0, "level": "scene"},
            {"tpl": "材料一次通过，节奏从容。", "polarity": "pos", "cause": False, "mood": 3, "health": 1, "level": "scene"},
            {"tpl": "同事帮着核对举证，少绕一趟。", "polarity": "pos", "cause": False, "mood": 3, "health": 0, "level": "scene"},
            {"tpl": "举证期限宽裕，没被赶着走。", "polarity": "pos", "cause": False, "mood": 2, "health": 0, "level": "scene"},
            {"tpl": "当事人语气急，解释了半天。", "polarity": "neg", "cause": True, "mood": -5, "health": 0, "level": "scene"},
            {"tpl": "材料反复补，卷宗理不清。", "polarity": "neg", "cause": True, "mood": -4, "health": -1, "level": "scene"},
            {"tpl": "卷宗堆成山，翻找费神。", "polarity": "neg", "cause": True, "mood": -3, "health": 0, "level": "scene"},
            {"tpl": "久坐对卷，颈椎和眼睛发僵。", "polarity": "neg", "cause": True, "mood": 0, "health": -3, "level": "scene"},
            {"tpl": "临时加咨询，计划被打乱。", "polarity": "neg", "cause": True, "mood": -3, "health": -1, "level": "scene"},
            {"tpl": "顺手整理了今日卷宗和举证清单。", "polarity": "neutral", "cause": False, "mood": 0, "health": 0, "level": "scene"},
            {"tpl": "记下了今天的开庭和期限节点。", "polarity": "neutral", "cause": False, "mood": 0, "health": 0, "level": "scene"},
            {"tpl": "和同事交换了一份案件的进展。", "polarity": "neutral", "cause": False, "mood": 0, "health": 0, "level": "scene"},
            {"tpl": "一处证据需更正，退回补记。", "polarity": "neg", "cause": True, "mood": -2, "health": 0, "income": -3, "level": "scene"}
        ],
        "decisions": [
            {"id": "l1", "type": "task_conflict", "period": "noon", "time": "11:40",
             "cause": "两份材料都要上午交，一份举证、一份答辩，时间挤在一起。",
             "options": [
                {"label": "先赶举证材料", "result": "先把举证交掉，答辩顺延到下午。", "delta": {"mood": -3, "health": -2, "hours": 0, "income": 0, "units": 1}, "axis": {"rush": 1}},
                {"label": "两件都慢慢做", "result": "按顺序一件件来，临交都有点紧。", "delta": {"mood": -5, "health": -2, "hours": 0.3, "income": 0, "units": 0}, "axis": {"alone": 1}},
                {"label": "找同事分工", "result": "请同事分担一部分材料，两件一起压住。", "delta": {"mood": 1, "health": 0, "hours": 0, "income": 0, "units": 1}, "axis": {"talk": 1, "help": 1}}
             ]},
            {"id": "l2", "type": "customer", "period": "noon", "time": "12:10",
             "cause": "一位当事人对案件进度或结果有疑虑，语气较急。",
             "options": [
                {"label": "耐心讲清案情风险", "result": "把进展和风险讲明白，当事人缓和下来。", "delta": {"mood": 2, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "help": 1}},
                {"label": "请合伙人接手", "result": "请资深合伙人接手，自己先顾手头案。", "delta": {"mood": -1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1}},
                {"label": "按规定回应", "result": "照规矩回应，不多解释，继续手头事。", "delta": {"mood": -3, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"alone": 1}}
             ]},
            {"id": "l3", "type": "coop", "period": "afternoon_low", "time": "15:00",
             "cause": "同事忙不过来，请你帮带看一份卷宗。",
             "options": [
                {"label": "帮着看一份", "result": "替他分担一份，对方记下人情，自己多忙一阵。", "delta": {"mood": 5, "health": -1, "hours": 0.4, "income": 0, "units": 1}, "axis": {"help": 1}},
                {"label": "先顾自己案件", "result": "手上材料还没看完，先保自己这片。", "delta": {"mood": -1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"alone": 1}},
                {"label": "教他核对要点", "result": "把核对要点告诉他，让他自己处理。", "delta": {"mood": 1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1}}
             ]},
            {"id": "l4", "type": "fault", "period": "evening_peak", "time": "17:30",
             "cause": "发现一份证据或笔录需核对，要翻找卷宗。",
             "options": [
                {"label": "当天核对归档", "result": "翻找核对后更正，晚走一小段。", "delta": {"mood": -2, "health": -1, "hours": 0.5, "income": 0, "units": 0}, "axis": {"rush": 1}},
                {"label": "请合伙人一起核", "result": "上报情况，一起核对处理。", "delta": {"mood": -2, "health": 0, "hours": 0.3, "income": 0, "units": 0}, "axis": {"talk": 1}},
                {"label": "先记下改天补", "result": "问题先记下，明天再处理，心里记着。", "delta": {"mood": -3, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"alone": 1}}
             ]},
            {"id": "l5", "type": "health", "period": "forenoon", "time": "10:30",
             "cause": "一早眼睛或腰不舒服，还撑得住，但状态往下掉。",
             "options": [
                {"label": "硬撑到下班", "result": "带病在岗，硬盯卷宗，身体又往下掉一截。", "delta": {"mood": -2, "health": -5, "hours": 0, "income": 0, "units": 0}, "axis": {"alone": 1, "run": 1}},
                {"label": "起身活动喝水", "result": "起来活动一下，少看几份。", "delta": {"mood": 1, "health": 2, "hours": 0, "income": 0, "units": -1}, "axis": {"rest": 1}},
                {"label": "向合伙人报备缓一缓", "result": "说明情况，安排轻一点的工作。", "delta": {"mood": 0, "health": 1, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "help": 1}}
             ]},
            {"id": "l6", "type": "family", "period": "morning_peak", "time": "08:50",
             "cause": "家里来电，老人或孩子有点事，需要你多惦记。",
             "options": [
                {"label": "先上完班再联系", "result": "挂了电话继续忙，心里一直惦记着家里。", "delta": {"mood": -3, "health": -1, "hours": 0, "income": 0, "units": 0}, "axis": {"alone": 1, "run": 1}},
                {"label": "请家人先照看", "result": "电话里交代清楚，请家人先顶着，晚点再联系。", "delta": {"mood": -1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "help": 1}},
                {"label": "请假回去处理", "result": "请假离岗，少上一段班，案件顺延交接。", "delta": {"mood": 1, "health": 0, "hours": -2, "income": -20, "units": -2}, "axis": {"rest": 1, "help": 1}}
             ]},
            {"id": "l7", "type": "pressure", "period": "evening_peak", "time": "17:20",
             "cause": "明早开庭，卷宗和举证要今晚备齐。",
             "options": [
                {"label": "留下来备齐材料", "result": "加班收尾，身体透支一截。", "delta": {"mood": -2, "health": -4, "hours": 2.0, "income": 0, "units": 2}, "axis": {"run": 1, "rush": 1}},
                {"label": "按自己节奏交", "result": "不被节点推着走，能备多少备多少。", "delta": {"mood": 0, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "沟通分部分担", "result": "说明进度，请协调人手分担。", "delta": {"mood": 1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1}}
             ]},
            {"id": "l8", "type": "rule", "period": "forenoon", "time": "10:10",
             "cause": "为省事，证据可以先交后补，笔录记录可以简化。",
             "options": [
                {"label": "守规按流程", "result": "按流程办理记录，慢一点，心里踏实。", "delta": {"mood": 1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "rest": 1}},
                {"label": "先交后补手续", "result": "省了手续，也埋了证据不清的隐患。", "delta": {"mood": -1, "health": -1, "hours": 0, "income": 2, "units": 0}, "axis": {"rush": 1, "alone": 1}},
                {"label": "不违规前提下从简", "result": "在守规矩的范围内把记录简化。", "delta": {"mood": 0, "health": 0, "hours": 0, "income": 1, "units": 0}, "axis": {"alone": 1}}
             ]},
            {"id": "l9", "type": "leisure", "period": "noon", "time": "12:40",
             "cause": "午休这段时间怎么安排？",
             "options": [
                {"label": "工位歇会儿", "result": "闭目养神，腰背松下来。", "delta": {"mood": 4, "health": 3, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "提前备下午材料", "result": "多整理下午案卷，坐得更久。", "delta": {"mood": -1, "health": -2, "hours": 0.5, "income": 0, "units": 1}, "axis": {"run": 1}},
                {"label": "下楼走走", "result": "出去透透气，活动一下。", "delta": {"mood": 3, "health": 2, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}}
             ]},
            {"id": "l10", "type": "overtime", "period": "evening", "time": "18:00",
             "cause": "手头还有尾事，要不要留下来加班？",
             "options": [
                {"label": "到点下班", "result": "按点走人，明天再收尾。", "delta": {"mood": 0, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "加两小时班", "result": "把尾事赶完，身体更累。", "delta": {"mood": -2, "health": -4, "hours": 2.0, "income": 0, "units": 2}, "axis": {"run": 1}},
                {"label": "帮同事分担一份收尾", "result": "接手同事一份材料收尾，对方记了人情，自己多忙一阵。", "delta": {"mood": 5, "health": -1, "hours": 0.5, "income": 0, "units": 1}, "axis": {"help": 1}}
             ]},
            {"id": "l11", "type": "rest", "period": "noon", "time": "12:50",
             "cause": "午休这一阵，工位和茶水间都空着，你怎么歇？",
             "options": [
                {"label": "工位眯一会儿", "result": "闭目养神，颈椎和腰松下来一截。", "delta": {"mood": 2, "health": 2, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "走廊站着透气", "result": "出去接杯水、走两步，肩颈活动开。", "delta": {"mood": 1, "health": 1, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "不歇接着写材料", "result": "赶着把材料清完，久坐又紧了一截。", "delta": {"mood": -1, "health": -2, "hours": 0, "income": 0, "units": 1}, "axis": {"run": 1, "alone": 1}}
             ]},
            {"id": "l12", "type": "leisure", "period": "night", "time": "21:30",
             "cause": "离开律所，楼道已经安静，这一晚怎么安排？",
             "options": [
                {"label": "回家吃饭早点休息", "result": "到家简单做点吃的，收拾完躺下，脑子松下来。", "delta": {"mood": 2, "health": 2, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "约同行小聚", "result": "跟同事出去吃了顿、聊了聊，心情舒展。", "delta": {"mood": 1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "help": 1}},
                {"label": "回去理明天案卷", "result": "回家又翻了翻没看完的卷宗，心里记着待办。", "delta": {"mood": -1, "health": -1, "hours": 0, "income": 0, "units": 0}, "axis": {"run": 1}}
             ]}
        ]
    },
    # ==================== 15. 金融分析师（固定薪·金融专业技术·数据截止驱动） ====================
    {
        "id": "financial_analyst",
        "name": "金融分析师",
        "cat": "2-06",
        "pay": {"model": "salary", "unitName": "份", "baseMonthly": 20000, "workDays": 21.75,
                "baseHours": 10.0, "baseUnits": 10, "baseIncome": 920},
        "persona": [
            {"role": "金融分析师 · 男 · 29 岁 · 上海", "sub": "硕士 · 未婚 · 租房 · 金融/投研",
             "tags": [["stat", "统计：性别/年龄/区域/学历/行业"], ["prob", "概率：婚姻/居住"], ["scene", "情景：数据/研报/事件"]]},
            {"role": "金融分析师 · 女 · 36 岁 · 成都", "sub": "本科 · 已婚 · 一个学龄前子女 · 与家人同住",
             "tags": [["stat", "统计：性别/年龄/区域/学历"], ["prob", "概率：婚姻/子女"], ["scene", "情景：数据/研报/事件"]]}
        ],
        "baseline": {
            "health": 67, "mood": 65, "hours": 10.0, "income": 920, "units": 10, "deliver": "研报/分析 10 份",
            "subHealth": "久坐对屏，颈椎和眼睛偏累", "subMood": "观点被认可有成就感，数据反复也烦",
            "incomeSub": "日底薪约 ¥920（月薪按日折算）+ 绩效", "hoursSub": "在岗时长含路演与核对", "deliverSub": "研报/分析 10 份",
            "ordersJ": "份数中位", "hoursJ": "长于标准坐班", "incomeJ": "专业技术高位区间", "deliverJ": "数据平稳",
            "conclude": "在岗约 10 小时，研报分析处于中位；收入以较高基薪为主，当天数据、建模、观点更新连轴，临近截止偏晚。",
            "eval": "一天大半在屏幕、数据和沟通之间，财报、模型、客户提问不断；收入在专业技术岗里偏上，靠长工时和研究积累换取。"
        },
        "profile": {
            "workForm": "工位研究", "coopDensity": "中", "coopForm": "投研团队配合", "lunch": "工位/楼下简餐",
            "pressure": "数据截止与观点更新", "social": "同事、客户、行业", "bodyLoad": "久坐对屏"
        },
        "voices": {
            "help": {"name": "肯搭把手的分析师", "sentence": "同事卡在数据上，你帮忙核对一份模型、理一张表，大家互相补位。", "soul": "你替同事核的这组数据，哪天报告出错谁来陪你一起改？", "line": "同事卡在数据上你帮忙核对一份模型、理一张表，{units} 份里有一份是帮团队分担的；表格上的人情，截止前才记得。"},
            "talk": {"name": "先把口径讲清的人", "sentence": "客户对观点有疑问，你先把假设和数据来源讲明白，把对立换成对齐。", "soul": "这一版的顺，是沟通磨出来的，还是数据本来就清楚？", "line": "客户对观点有疑问你先把假设和来源讲清楚，{units} 份是这样一句句对齐下来的。"},
            "run": {"name": "赶着截止走的人", "sentence": "你把进度压在数据更新和研报节点上，一份接一份往前推。", "soul": "赶出来的这些分析，是真说了判断，还是只赶在了截止前？", "line": "今天对屏 {hours} 小时、产出 {units} 份，进度压在数据和节点上，一份接一份往前赶。"},
            "rest": {"name": "算得清也歇得住的人", "sentence": "间隙你肯离开工位缓一缓，没把连轴转当成标配。", "soul": "这片刻歇着，是摸鱼，还是颈椎在求你别再硬顶？", "line": "间隙你肯离开工位缓一缓，{units} 份没有硬扛满，状态还收得住。"},
            "neutral": {"name": "稳稳做完一天的分析师", "sentence": "按节奏把今天的数据和研报处理完，不急不躁。", "soul": "你写下的这些判断，行情走过之后还有多少人翻得出来？", "line": "按节奏做完今天 {units} 份，不急不躁，和团队里多数分析师的一天差不多。"}
        },
        "events": {
            "pool": {
                "action": ["核对财务数据", "更新模型假设", "撰写研报观点", "整理行业数据", "回应客户提问", "回测模型结果"],
                "place": ["工位", "会议室", "路演区", "走廊", "茶水间", "数据后台"],
                "env": ["空调偏凉", "办公室灯一直亮着", "窗外天擦黑", "楼里人不多", "屏幕数据滚动", "工位比较挤"],
                "body": ["颈椎发僵", "眼睛发干", "精神尚可", "肩膀发酸", "脑子清楚"],
                "pos": ["模型一次跑通", "数据交叉对上", "观点被客户认可", "同事帮着看了张表", "研报按时发出", "口径对齐顺利"],
                "neg": ["客户追问数据", "财报数据反复", "模型结果对不上", "久坐脖子发硬", "临时加分析", "一处数据需更正"]
            },
            "slots": {
                "wake": [
                    {"tpl": "早起赶通勤，到工位先开电脑看隔夜数据。", "polarity": "neutral"},
                    {"tpl": "楼下买了杯咖啡，边走边看行业早间消息。", "polarity": "neutral"},
                    {"tpl": "{pos}", "polarity": "pos"},
                    {"tpl": "到工位先{action}，扫了眼今天的截止和排期。", "polarity": "neutral"},
                    {"tpl": "手机弹出天气，{env}。", "polarity": "neutral"},
                    {"tpl": "昨晚改模型到挺晚，坐下还发懵，先灌了口水。", "polarity": "neg", "delta": {"health": -2}}
                ],
                "morning_peak": [
                    {"tpl": "晨会同步行业和持仓观点，领了今天的报告。", "polarity": "neutral"},
                    {"tpl": "先核对刚出的财报和行业数据。", "polarity": "neutral"},
                    {"tpl": "{place}，你{action}。", "polarity": "neutral"},
                    {"tpl": "同事过来对一个模型假设。", "polarity": "neutral"},
                    {"tpl": "客户追问一份观点的依据，得先排时间。", "polarity": "neg"},
                    {"tpl": "{pos}", "polarity": "pos"}
                ],
                "forenoon": [
                    {"tpl": "更新模型，把新数据填进假设里。", "polarity": "neutral"},
                    {"tpl": "回工位撰写研报和观点段落。", "polarity": "neutral"},
                    {"tpl": "{place}，你{action}。", "polarity": "neutral"},
                    {"tpl": "数据要再交叉核对一遍，怕口径不一致。", "polarity": "neutral"},
                    {"tpl": "{pos}", "polarity": "pos"},
                    {"tpl": "模型结果对不上，得翻口径排查。", "polarity": "neg"}
                ],
                "noon": [
                    {"tpl": "楼下简餐，和邻桌同事聊了聊行业判断。", "polarity": "neutral"},
                    {"tpl": "回工位歇了会儿，{body}。", "polarity": "neutral"},
                    {"tpl": "没顾上午休，又被叫去回客户一个问题。", "polarity": "neg"},
                    {"tpl": "{pos}", "polarity": "pos"},
                    {"tpl": "翻了翻手机，回了条家里消息。", "polarity": "neutral"},
                    {"tpl": "把上午没写完的观点先理齐。", "polarity": "neutral"}
                ],
                "afternoon_low": [
                    {"tpl": "按反馈调整研报，改了一版结论。", "polarity": "neutral"},
                    {"tpl": "接到路演/客户沟通安排，记了下对接人。", "polarity": "neutral"},
                    {"tpl": "{place}，你{action}。", "polarity": "neutral"},
                    {"tpl": "同事卡住，拉你帮忙一起看张数据表。", "polarity": "neutral"},
                    {"tpl": "{pos}", "polarity": "pos"},
                    {"tpl": "一组财报数据反复，得盯着更新。", "polarity": "neg"}
                ],
                "evening_peak": [
                    {"tpl": "下班前汇总今日报告进度，更新看板。", "polarity": "neutral"},
                    {"tpl": "同事来请教一段模型思路。", "polarity": "neutral"},
                    {"tpl": "{pos}", "polarity": "pos"},
                    {"tpl": "客户催问这一份的观点更新时间。", "polarity": "neg"},
                    {"tpl": "发现一份财务数据需要更正核对。", "polarity": "neutral"},
                    {"tpl": "久坐一天，颈椎和眼睛发僵。", "polarity": "neg", "delta": {"health": -1}}
                ],
                "evening": [
                    {"tpl": "留下来把这一份研报再提一版。", "polarity": "neutral"},
                    {"tpl": "对着模型结果再核对一遍口径。", "polarity": "neutral"},
                    {"tpl": "和同事交换了一份行业的判断。", "polarity": "neutral"},
                    {"tpl": "手上还有份数据，再补一段。", "polarity": "neutral"},
                    {"tpl": "把明天要跟的更新记到备忘。", "polarity": "neutral"},
                    {"tpl": "{env}，裹了裹外套。", "polarity": "neutral"}
                ],
                "night": [
                    {"tpl": "看了眼待办，把明天要理的报告记下。", "polarity": "neutral"},
                    {"tpl": "对屏一天，颈椎发僵，活动了下。", "polarity": "neg", "delta": {"health": -2}},
                    {"tpl": "到家放下包，松了口气。", "polarity": "neutral", "ctx": "life"},
                    {"tpl": "做饭或点了份外卖，慢慢吃。", "polarity": "neutral", "ctx": "life"},
                    {"tpl": "给家里回了条消息，说已到家。", "polarity": "neutral", "ctx": "life"}
                ],
                "bedtime": [
                    {"tpl": "洗漱完躺下，脑子里还过了过明天的数据。", "polarity": "neutral"},
                    {"tpl": "刷了会儿财经资讯，眼皮慢慢沉下来。", "polarity": "neutral"},
                    {"tpl": "想起白天一组对不上的数据，心里记挂着。", "polarity": "neg"},
                    {"tpl": "和家人聊了两句家常。", "polarity": "pos"},
                    {"tpl": "定好闹钟，关灯躺下。", "polarity": "neutral"}
                ],
                "late_night": [
                    {"tpl": "办公室只剩几盏灯，你对着屏幕把模型再过一遍。", "polarity": "neutral"},
                    {"tpl": "群里还在对数据口径，你逐条回了消息。", "polarity": "neutral"},
                    {"tpl": "{place}，你{action}。", "polarity": "neutral"},
                    {"tpl": "揉揉发胀的眼睛，把这一版结论提交上去。", "polarity": "neg", "delta": {"health": -1}},
                    {"tpl": "行业数据又更新了一批，先翻了眼后台。", "polarity": "neg"},
                    {"tpl": "模型结果终于跑通，松了口气。", "polarity": "pos"}
                ],
                "late_dawn": [
                    {"tpl": "看了眼时间已经过了零点，把剩下的数据收好。", "polarity": "neutral"},
                    {"tpl": "凌晨的楼里很静，合上电脑前又核对了一遍报告。", "polarity": "neutral"},
                    {"tpl": "把明天要接着更新的部分记在待办里。", "polarity": "neutral"},
                    {"tpl": "脖子和肩膀发僵，起身活动了两下。", "polarity": "neg", "delta": {"health": -1}},
                    {"tpl": "最后跑了一遍模型，确认没把问题带上。", "polarity": "pos"},
                    {"tpl": "困意一阵阵上来，全靠这杯咖啡撑着。", "polarity": "neg"}
                ],
                "off": [
                    {"stage": "commute", "t": "合上电脑，顺着下班的人流往写字楼外走，办公室灯慢慢熄了。"},
                    {"stage": "commute", "t": "路边小店吃了碗热面，胃里暖过来。"},
                    {"stage": "home", "t": "回到住处，把电脑包和工牌挂好。"},
                    {"stage": "home", "t": "到家放下包，松了口气。"},
                    {"stage": "home", "t": "做饭或点了份外卖，慢慢吃。"},
                    {"stage": "home", "t": "冲掉一天的疲惫，坐下缓了一会儿。"},
                    {"stage": "bed", "t": "给家里报了声平安，躺下揉了揉脖子。"},
                    {"stage": "bed", "t": "洗完澡定好闹钟，把明天要更新的报告列好。"}
                ]
            }
        },
        "mod": [
            {"tpl": "模型一次跑通，省了来回改。", "polarity": "pos", "cause": False, "mood": 4, "health": 1, "level": "scene"},
            {"tpl": "数据交叉对上，心里舒服一截。", "polarity": "pos", "cause": False, "mood": 5, "health": 0, "level": "scene"},
            {"tpl": "研报按时发出，节奏从容。", "polarity": "pos", "cause": False, "mood": 3, "health": 1, "level": "scene"},
            {"tpl": "同事帮着看了张表，少绕一趟。", "polarity": "pos", "cause": False, "mood": 3, "health": 0, "level": "scene"},
            {"tpl": "口径对齐顺利，一次对上。", "polarity": "pos", "cause": False, "mood": 2, "health": 0, "level": "scene"},
            {"tpl": "客户追问数据，得再解释。", "polarity": "neg", "cause": True, "mood": -5, "health": -1, "level": "scene"},
            {"tpl": "财报数据反复，得反复盯更新。", "polarity": "neg", "cause": True, "mood": -4, "health": -1, "level": "scene"},
            {"tpl": "模型结果对不上，翻口径排查。", "polarity": "neg", "cause": True, "mood": -4, "health": -1, "level": "scene"},
            {"tpl": "久坐一天，颈椎和眼睛发僵。", "polarity": "neg", "cause": True, "mood": 0, "health": -3, "level": "scene"},
            {"tpl": "临时通知留下赶报告，计划被打乱。", "polarity": "neg", "cause": True, "mood": -3, "health": -1, "level": "scene"},
            {"tpl": "顺手整理了桌面的模型和数据表。", "polarity": "neutral", "cause": False, "mood": 0, "health": 0, "level": "scene"},
            {"tpl": "记了一笔当天报告和待办。", "polarity": "neutral", "cause": False, "mood": 0, "health": 0, "level": "scene"},
            {"tpl": "和同事交换了一份行业的进展。", "polarity": "neutral", "cause": False, "mood": 0, "health": 0, "level": "scene"},
            {"tpl": "一处数据需更正，退回补核。", "polarity": "neg", "cause": True, "mood": -2, "health": 0, "income": -3, "level": "scene"}
        ],
        "decisions": [
            {"id": "f1", "type": "task_conflict", "period": "noon", "time": "11:52",
             "cause": "两份研报都要赶截止，一份行业、一份个股，时间挤在一起。",
             "options": [
                {"label": "先赶截止紧的一份", "result": "先把紧的交掉，另一份顺延到下午。", "delta": {"mood": -3, "health": -2, "hours": 0, "income": 0, "units": 1}, "axis": {"rush": 1}},
                {"label": "两份都慢慢做", "result": "按顺序一件件来，临交都有点紧。", "delta": {"mood": -5, "health": -2, "hours": 0.3, "income": 0, "units": 0}, "axis": {"alone": 1}},
                {"label": "找同事分工", "result": "请同事分担一部分表格，两份一起压住。", "delta": {"mood": 1, "health": 0, "hours": 0, "income": 0, "units": 1}, "axis": {"talk": 1, "help": 1}}
             ]},
            {"id": "f2", "type": "customer", "period": "noon", "time": "12:10",
             "cause": "一位客户对观点或数据来源有疑问，语气较急。",
             "options": [
                {"label": "耐心讲清假设来源", "result": "把假设和数据来源讲明白，客户缓和下来。", "delta": {"mood": 2, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "help": 1}},
                {"label": "请资深接手", "result": "请资深分析师接手，自己先顾手头报告。", "delta": {"mood": -1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1}},
                {"label": "按规定回应", "result": "照规矩回应，不多解释，继续手头事。", "delta": {"mood": -3, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"alone": 1}}
             ]},
            {"id": "f3", "type": "coop", "period": "afternoon_low", "time": "15:00",
             "cause": "同事忙不过来，请你帮带核对一份数据表。",
             "options": [
                {"label": "帮着核一份", "result": "替他分担一份，对方记下人情，自己多忙一阵。", "delta": {"mood": 5, "health": -1, "hours": 0.4, "income": 0, "units": 1}, "axis": {"help": 1}},
                {"label": "先顾自己报告", "result": "手上报告还没做完，先保自己这片。", "delta": {"mood": -1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"alone": 1}},
                {"label": "教他核对口径", "result": "把核对要点告诉他，让他自己处理。", "delta": {"mood": 1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1}}
             ]},
            {"id": "f4", "type": "fault", "period": "evening_peak", "time": "17:30",
             "cause": "发现一份财务数据需更正，要翻找后台核对。",
             "options": [
                {"label": "当天更正归档", "result": "翻找核对后更正，晚走一小段。", "delta": {"mood": -2, "health": -1, "hours": 0.5, "income": 0, "units": 0}, "axis": {"rush": 1}},
                {"label": "请资深一起核", "result": "上报情况，一起核对处理。", "delta": {"mood": -2, "health": 0, "hours": 0.3, "income": 0, "units": 0}, "axis": {"talk": 1}},
                {"label": "先记下改天改", "result": "问题先记下，明天再处理，心里记着。", "delta": {"mood": -3, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"alone": 1}}
             ]},
            {"id": "f5", "type": "health", "period": "forenoon", "time": "10:30",
             "cause": "一早眼睛或颈椎不舒服，还撑得住，但状态往下掉。",
             "options": [
                {"label": "硬撑到下班", "result": "带病在岗，硬盯屏幕，身体又往下掉一截。", "delta": {"mood": -2, "health": -5, "hours": 0, "income": 0, "units": 0}, "axis": {"alone": 1, "run": 1}},
                {"label": "起身活动喝水", "result": "起来活动一下，少做几份。", "delta": {"mood": 1, "health": 2, "hours": 0, "income": 0, "units": -1}, "axis": {"rest": 1}},
                {"label": "向主管报备缓一缓", "result": "说明情况，安排轻一点的工作。", "delta": {"mood": 0, "health": 1, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "help": 1}}
             ]},
            {"id": "f6", "type": "family", "period": "morning_peak", "time": "08:50",
             "cause": "家里来电，老人或孩子有点事，需要你多惦记。",
             "options": [
                {"label": "先上完班再联系", "result": "挂了电话继续忙，心里一直惦记着家里。", "delta": {"mood": -3, "health": -1, "hours": 0, "income": 0, "units": 0}, "axis": {"alone": 1, "run": 1}},
                {"label": "请家人先照看", "result": "电话里交代清楚，请家人先顶着，晚点再联系。", "delta": {"mood": -1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "help": 1}},
                {"label": "请假回去处理", "result": "请假离岗，少上一段班，报告顺延交接。", "delta": {"mood": 1, "health": 0, "hours": -2, "income": -20, "units": -2}, "axis": {"rest": 1, "help": 1}}
             ]},
            {"id": "f7", "type": "pressure", "period": "evening_peak", "time": "17:20",
             "cause": "明早纪要要出，今晚模型和数据要更新完。",
             "options": [
                {"label": "留下来赶完", "result": "加班收尾，身体透支一截。", "delta": {"mood": -2, "health": -4, "hours": 2.0, "income": 0, "units": 2}, "axis": {"run": 1, "rush": 1}},
                {"label": "按自己节奏交", "result": "不被截止推着走，能交多少交多少。", "delta": {"mood": 0, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "沟通分部分担", "result": "说明进度，请协调人手分担。", "delta": {"mood": 1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1}}
             ]},
            {"id": "f8", "type": "rule", "period": "forenoon", "time": "10:10",
             "cause": "为省事，数据可以先出后核，观点结论可以简化。",
             "options": [
                {"label": "守规按流程", "result": "按流程核对记录，慢一点，心里踏实。", "delta": {"mood": 1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "rest": 1}},
                {"label": "先出后核", "result": "省了手续，也埋了数据不清的隐患。", "delta": {"mood": -1, "health": -1, "hours": 0, "income": 2, "units": 0}, "axis": {"rush": 1, "alone": 1}},
                {"label": "不违规前提下从简", "result": "在守规矩的范围内把分析简化。", "delta": {"mood": 0, "health": 0, "hours": 0, "income": 1, "units": 0}, "axis": {"alone": 1}}
             ]},
            {"id": "f9", "type": "leisure", "period": "noon", "time": "12:40",
             "cause": "午休这段时间怎么安排？",
             "options": [
                {"label": "工位歇会儿", "result": "闭目养神，腰背松下来。", "delta": {"mood": 4, "health": 3, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "提前备下午报告", "result": "多整理下午数据，坐得更久。", "delta": {"mood": -1, "health": -2, "hours": 0.5, "income": 0, "units": 1}, "axis": {"run": 1}},
                {"label": "下楼走走", "result": "出去透透气，活动一下。", "delta": {"mood": 3, "health": 2, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}}
             ]},
            {"id": "f10", "type": "overtime", "period": "evening", "time": "18:00",
             "cause": "手头还有尾事，要不要留下来加班？",
             "options": [
                {"label": "到点下班", "result": "按点走人，明天再收尾。", "delta": {"mood": 0, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "加两小时班", "result": "把尾事赶完，身体更累。", "delta": {"mood": -2, "health": -4, "hours": 2.0, "income": 0, "units": 2}, "axis": {"run": 1}},
                {"label": "帮同事分担一份收尾", "result": "接手同事一份表格收尾，对方记了人情，自己多忙一阵。", "delta": {"mood": 5, "health": -1, "hours": 0.5, "income": 0, "units": 1}, "axis": {"help": 1}}
             ]},
            {"id": "f11", "type": "rest", "period": "noon", "time": "12:50",
             "cause": "午休这一阵，工位和茶水间都空着，你怎么歇？",
             "options": [
                {"label": "工位眯一会儿", "result": "闭目养神，颈椎和腰松下来一截。", "delta": {"mood": 2, "health": 2, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "走廊站着透气", "result": "出去接杯水、走两步，肩颈活动开。", "delta": {"mood": 1, "health": 1, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "不歇接着做模型", "result": "赶着把表格清完，久坐又紧了一截。", "delta": {"mood": -1, "health": -2, "hours": 0, "income": 0, "units": 1}, "axis": {"run": 1, "alone": 1}}
             ]},
            {"id": "f12", "type": "leisure", "period": "night", "time": "21:30",
             "cause": "离开公司，楼道已经安静，这一晚怎么安排？",
             "options": [
                {"label": "回家吃饭早点休息", "result": "到家简单做点吃的，收拾完躺下，脑子松下来。", "delta": {"mood": 2, "health": 2, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "约同事小聚", "result": "跟同事出去吃了顿、聊了聊，心情舒展。", "delta": {"mood": 1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "help": 1}},
                {"label": "回去理明天报告", "result": "回家又翻了翻没做完的分析，心里记着待办。", "delta": {"mood": -1, "health": -1, "hours": 0, "income": 0, "units": 0}, "axis": {"run": 1}}
             ]}
        ]
    },
    # ==================== 16. 高校教师（固定薪·教育专业技术·课时科研并行） ====================
    {
        "id": "university_teacher",
        "name": "高校教师",
        "cat": "2-03",
        "pay": {"model": "salary", "unitName": "课时", "baseMonthly": 13000, "workDays": 21.75,
                "baseHours": 8.5, "baseUnits": 8, "baseIncome": 598},
        "persona": [
            {"role": "高校教师 · 男 · 36 岁 · 武汉", "sub": "博士 · 已婚 · 一个学龄前子女 · 与家人同住",
             "tags": [["stat", "统计：性别/年龄/区域/学历/行业"], ["prob", "概率：婚姻/子女"], ["scene", "情景：备课/课堂/事件"]]},
            {"role": "高校教师 · 女 · 42 岁 · 南京", "sub": "硕士 · 已婚 · 两个孩子 · 租房通勤",
             "tags": [["stat", "统计：性别/年龄/区域/学历"], ["prob", "概率：婚姻/子女"], ["scene", "情景：备课/课堂/事件"]]}
        ],
        "baseline": {
            "health": 70, "mood": 68, "hours": 8.5, "income": 598, "units": 8, "deliver": "授课/指导 8 课时",
            "subHealth": "讲课久坐，嗓子和腰偏累", "subMood": "学生开窍有成就感，论文修改也磨人",
            "incomeSub": "日底薪约 ¥598（月薪按日折算）+ 教研", "hoursSub": "在岗时长含备课与答疑", "deliverSub": "授课/指导 8 课时",
            "ordersJ": "课时中位", "hoursJ": "接近标准坐班", "incomeJ": "专业技术中高位", "deliverJ": "教学平稳",
            "conclude": "在岗约 8.5 小时，授课指导处于中位；收入以基薪为主，当天备课、讲课、改论文连轴，节点处偏晚。",
            "eval": "一天大半在教室、办公室和文献之间，学生提问、论文、教研会不断；收入在专业技术岗里中高位，靠资历和教研积累换取。"
        },
        "profile": {
            "workForm": "教研办公", "coopDensity": "中", "coopForm": "教学科研配合", "lunch": "教工食堂",
            "pressure": "课时与论文节点", "social": "学生、同事、课题组", "bodyLoad": "久坐讲课"
        },
        "voices": {
            "help": {"name": "肯帮带学生的老师", "sentence": "同学卡在读论文上，你多讲一段思路、带一遍方法，师生之间互相扶持。", "soul": "你替学生讲的这一段，哪天他独立做研究时还记得吗？", "line": "同学卡在读论文上你多讲一段思路、带一遍方法，{units} 课时里有一份是给学生补的；课堂上的扶持，毕业之后才想起。"},
            "talk": {"name": "先把问题讲透的人", "sentence": "学生有疑问，你先把概念和步骤讲明白，把困惑换成理解。", "soul": "今天这份明白，是耐心磨出来的，还是内容本来就清楚？", "line": "学生有疑问你先把概念和步骤讲明白，{units} 课时是这样一句句讲透的。"},
            "run": {"name": "赶着课时走的人", "sentence": "你把进度压在备课和论文上，一讲接一讲往前推。", "soul": "赶出来的这些课时，是真教会了学生，还是只赶在了下课前？", "line": "今天在岗 {hours} 小时、完成 {units} 课时，进度压在备课和论文上，一讲接一讲往前赶。"},
            "rest": {"name": "讲得完也歇得住的人", "sentence": "间隙你肯在办公室缓一缓，没把连轴转当成标配。", "soul": "这片刻歇着，是摸鱼，还是嗓子在提醒你？", "line": "间隙你肯在办公室缓一缓，{units} 课时没有硬扛满，状态还收得住。"},
            "neutral": {"name": "稳稳讲完一天的老师", "sentence": "按教学计划把今天的课和指导上完，不急不躁。", "soul": "经你手带过的这些学生，几年之后还会想起这门课吗？", "line": "按计划上完今天 {units} 课时，不急不躁，和校园里多数老师的一天差不多。"}
        },
        "events": {
            "pool": {
                "action": ["备课整理课件", "课堂讲授", "课后答疑", "批改学生论文", "查阅文献", "开教研会"],
                "place": ["教室", "教研室", "办公室", "图书馆", "课题组", "教工食堂"],
                "env": ["室内安静", "空调适宜", "窗外天擦黑", "走廊有人经过", "办公室灯亮着", "书堆了几摞"],
                "body": ["嗓子发干", "腰有点僵", "精神尚可", "肩膀发酸", "脑子清楚"],
                "pos": ["学生听懂点头", "同事当面道谢", "课件一次通过", "论文改出思路", "教研安排顺利", "答疑顺畅"],
                "neg": ["学生反复追问", "论文反复改", "教案堆成山", "久坐腰酸", "临时加答疑", "成绩需核对"]
            },
            "slots": {
                "wake": [
                    {"tpl": "早起通勤到学校，先去办公室开电脑整理课件。", "polarity": "neutral"},
                    {"tpl": "路上买了份早点，边走边看昨夜学生留言。", "polarity": "neutral"},
                    {"tpl": "{pos}", "polarity": "pos"},
                    {"tpl": "到工位先{action}，扫了眼今天的课时和安排。", "polarity": "neutral"},
                    {"tpl": "手机弹出天气，{env}。", "polarity": "neutral"},
                    {"tpl": "昨晚改论文到挺晚，坐下还发懵，先灌了口水。", "polarity": "neg", "delta": {"health": -2}}
                ],
                "morning_peak": [
                    {"tpl": "教研会同步本周教学安排，领了今天的课。", "polarity": "neutral"},
                    {"tpl": "先去教室上上午的课，顺着提纲讲。", "polarity": "neutral"},
                    {"tpl": "{place}，你{action}。", "polarity": "neutral"},
                    {"tpl": "同事过来对一份教研材料。", "polarity": "neutral"},
                    {"tpl": "一位学生课后追着问问题，得留时间。", "polarity": "neg"},
                    {"tpl": "{pos}", "polarity": "pos"}
                ],
                "forenoon": [
                    {"tpl": "回办公室批改学生论文，标出修改意见。", "polarity": "neutral"},
                    {"tpl": "查阅文献，补课件里的案例。", "polarity": "neutral"},
                    {"tpl": "{place}，你{action}。", "polarity": "neutral"},
                    {"tpl": "论文论点要再核对一遍，怕站不住。", "polarity": "neutral"},
                    {"tpl": "{pos}", "polarity": "pos"},
                    {"tpl": "学生又补来一稿，材料要重新理。", "polarity": "neg"}
                ],
                "noon": [
                    {"tpl": "教工食堂吃饭，和邻桌同事聊了聊教学安排。", "polarity": "neutral"},
                    {"tpl": "回办公室歇了会儿，{body}。", "polarity": "neutral"},
                    {"tpl": "没顾上午休，又被叫去答疑一位学生。", "polarity": "neg"},
                    {"tpl": "{pos}", "polarity": "pos"},
                    {"tpl": "回了几条学生消息，约了下次面谈。", "polarity": "neutral"},
                    {"tpl": "把上午没批完的论文先理齐。", "polarity": "neutral"}
                ],
                "afternoon_low": [
                    {"tpl": "按反馈调整课件，改了一版提纲。", "polarity": "neutral"},
                    {"tpl": "课题组讨论近期研究进度。", "polarity": "neutral"},
                    {"tpl": "{place}，你{action}。", "polarity": "neutral"},
                    {"tpl": "同事卡住，拉你帮忙看份教研材料。", "polarity": "neutral"},
                    {"tpl": "{pos}", "polarity": "pos"},
                    {"tpl": "一篇论文逻辑对不上，得再理框架。", "polarity": "neg"}
                ],
                "evening_peak": [
                    {"tpl": "下班前汇总今日课时和答疑，更新记录。", "polarity": "neutral"},
                    {"tpl": "同事来请教一段教研思路。", "polarity": "neutral"},
                    {"tpl": "{pos}", "polarity": "pos"},
                    {"tpl": "明天要用的课件还没备完。", "polarity": "neg"},
                    {"tpl": "发现一份教案或成绩记录需核对。", "polarity": "neutral"},
                    {"tpl": "久坐一天，腰和嗓子发僵。", "polarity": "neg", "delta": {"health": -1}}
                ],
                "evening": [
                    {"tpl": "留下来把明天的备课再理一版。", "polarity": "neutral"},
                    {"tpl": "对着论文提纲再核对一遍论点。", "polarity": "neutral"},
                    {"tpl": "和同事交换了一份教研进度。", "polarity": "neutral"},
                    {"tpl": "手上还有份材料，再补一段。", "polarity": "neutral"},
                    {"tpl": "把明天要跟的答疑记到备忘。", "polarity": "neutral"},
                    {"tpl": "{env}，裹了裹外套。", "polarity": "neutral"}
                ],
                "night": [
                    {"tpl": "看了眼待办，把明天要上的课记下。", "polarity": "neutral"},
                    {"tpl": "久坐一天，腰发僵，活动了下。", "polarity": "neg", "delta": {"health": -2}},
                    {"tpl": "到家放下包，松了口气。", "polarity": "neutral", "ctx": "life"},
                    {"tpl": "做饭或点了份外卖，慢慢吃。", "polarity": "neutral", "ctx": "life"},
                    {"tpl": "给家里回了条消息，说已到家。", "polarity": "neutral", "ctx": "life"}
                ],
                "bedtime": [
                    {"tpl": "洗漱完躺下，脑子里还过了过明天的课。", "polarity": "neutral"},
                    {"tpl": "翻了会儿专业书，眼皮慢慢沉下来。", "polarity": "neutral"},
                    {"tpl": "想起白天一篇对不上的论文，心里记挂着。", "polarity": "neg"},
                    {"tpl": "和家人聊了两句家常。", "polarity": "pos"},
                    {"tpl": "定好闹钟，关灯躺下。", "polarity": "neutral"}
                ],
                "off": [
                    {"stage": "commute", "t": "合上电脑，顺着教学楼走廊往外走，办公室灯慢慢熄了。"},
                    {"stage": "commute", "t": "路边小店吃了碗热面，胃里暖过来。"},
                    {"stage": "home", "t": "回到住处，把电脑包和钥匙放好。"},
                    {"stage": "home", "t": "到家放下包，先歇一会儿。"},
                    {"stage": "home", "t": "做饭或点了份外卖，慢慢吃。"},
                    {"stage": "home", "t": "冲掉一天的疲惫，坐下缓了一会儿。"},
                    {"stage": "bed", "t": "给家里报了声平安，躺下揉了揉发酸的腰。"},
                    {"stage": "bed", "t": "洗完澡定好闹钟，把明天要备的课列好。"}
                ]
            }
        },
        "mod": [
            {"tpl": "学生听懂点头，心里踏实一截。", "polarity": "pos", "cause": False, "mood": 5, "health": 0, "level": "scene"},
            {"tpl": "同事道谢，关系融洽。", "polarity": "pos", "cause": False, "mood": 4, "health": 0, "level": "scene"},
            {"tpl": "课件一次通过，节奏从容。", "polarity": "pos", "cause": False, "mood": 3, "health": 1, "level": "scene"},
            {"tpl": "论文改出思路，少绕一趟。", "polarity": "pos", "cause": False, "mood": 3, "health": 0, "level": "scene"},
            {"tpl": "教研安排顺利，没被赶着走。", "polarity": "pos", "cause": False, "mood": 2, "health": 0, "level": "scene"},
            {"tpl": "学生反复追问，解释了半天。", "polarity": "neg", "cause": True, "mood": -5, "health": 0, "level": "scene"},
            {"tpl": "论文反复改，框架理不清。", "polarity": "neg", "cause": True, "mood": -4, "health": -1, "level": "scene"},
            {"tpl": "教案堆成山，翻找费神。", "polarity": "neg", "cause": True, "mood": -3, "health": 0, "level": "scene"},
            {"tpl": "久坐讲课，腰和嗓子发僵。", "polarity": "neg", "cause": True, "mood": 0, "health": -3, "level": "scene"},
            {"tpl": "临时加答疑，计划被打乱。", "polarity": "neg", "cause": True, "mood": -3, "health": -1, "level": "scene"},
            {"tpl": "顺手整理了今日课件和论文清单。", "polarity": "neutral", "cause": False, "mood": 0, "health": 0, "level": "scene"},
            {"tpl": "记下了今天的课时和答疑安排。", "polarity": "neutral", "cause": False, "mood": 0, "health": 0, "level": "scene"},
            {"tpl": "和同事交换了一份教研进度。", "polarity": "neutral", "cause": False, "mood": 0, "health": 0, "level": "scene"},
            {"tpl": "一处成绩需更正，退回补记。", "polarity": "neg", "cause": True, "mood": -2, "health": 0, "income": -3, "level": "scene"}
        ],
        "decisions": [
            {"id": "u1", "type": "task_conflict", "period": "noon", "time": "11:40",
             "cause": "备课和批改论文两件事都要上午处理，时间挤在一起。",
             "options": [
                {"label": "先赶备课", "result": "先把课件备完，批改顺延到下午。", "delta": {"mood": -3, "health": -2, "hours": 0, "income": 0, "units": 1}, "axis": {"rush": 1}},
                {"label": "两件都慢慢做", "result": "按顺序一件件来，临交都有点紧。", "delta": {"mood": -5, "health": -2, "hours": 0.3, "income": 0, "units": 0}, "axis": {"alone": 1}},
                {"label": "找同事分工", "result": "请同事分担一部分教研材料，两件一起压住。", "delta": {"mood": 1, "health": 0, "hours": 0, "income": 0, "units": 1}, "axis": {"talk": 1, "help": 1}}
             ]},
            {"id": "u2", "type": "customer", "period": "noon", "time": "12:10",
             "cause": "一位学生对成绩或课程安排有疑问，语气较急。",
             "options": [
                {"label": "耐心讲清要求", "result": "把成绩构成和步骤讲明白，学生缓和下来。", "delta": {"mood": 2, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "help": 1}},
                {"label": "请教研室接手", "result": "请教研室负责人接手，自己先顾手头课。", "delta": {"mood": -1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1}},
                {"label": "按规定回应", "result": "照规矩回应，不多解释，继续手头事。", "delta": {"mood": -3, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"alone": 1}}
             ]},
            {"id": "u3", "type": "coop", "period": "afternoon_low", "time": "15:00",
             "cause": "同事忙不过来，请你帮带一份教研材料。",
             "options": [
                {"label": "帮着做一份", "result": "替他分担一份，对方记下人情，自己多忙一阵。", "delta": {"mood": 5, "health": -1, "hours": 0.4, "income": 0, "units": 1}, "axis": {"help": 1}},
                {"label": "先顾自己课程", "result": "手上课还没备完，先保自己这片。", "delta": {"mood": -1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"alone": 1}},
                {"label": "教他整理要点", "result": "把整理要点告诉他，让他自己处理。", "delta": {"mood": 1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1}}
             ]},
            {"id": "u4", "type": "fault", "period": "evening_peak", "time": "17:30",
             "cause": "发现一份教案或成绩记录需核对，要翻找材料。",
             "options": [
                {"label": "当天更正归档", "result": "翻找核对后更正，晚走一小段。", "delta": {"mood": -2, "health": -1, "hours": 0.5, "income": 0, "units": 0}, "axis": {"rush": 1}},
                {"label": "请教研室一起核", "result": "上报情况，一起核对处理。", "delta": {"mood": -2, "health": 0, "hours": 0.3, "income": 0, "units": 0}, "axis": {"talk": 1}},
                {"label": "先记下改天补", "result": "问题先记下，明天再处理，心里记着。", "delta": {"mood": -3, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"alone": 1}}
             ]},
            {"id": "u5", "type": "health", "period": "forenoon", "time": "10:30",
             "cause": "一早嗓子或腰不舒服，还撑得住，但状态往下掉。",
             "options": [
                {"label": "硬撑到下班", "result": "带病在岗，硬讲课程，身体又往下掉一截。", "delta": {"mood": -2, "health": -5, "hours": 0, "income": 0, "units": 0}, "axis": {"alone": 1, "run": 1}},
                {"label": "起身活动喝水", "result": "起来活动一下，少讲几节。", "delta": {"mood": 1, "health": 2, "hours": 0, "income": 0, "units": -1}, "axis": {"rest": 1}},
                {"label": "向教研室报备缓一缓", "result": "说明情况，安排轻一点的工作。", "delta": {"mood": 0, "health": 1, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "help": 1}}
             ]},
            {"id": "u6", "type": "family", "period": "morning_peak", "time": "08:50",
             "cause": "家里来电，老人或孩子有点事，需要你多惦记。",
             "options": [
                {"label": "先上完班再联系", "result": "挂了电话继续忙，心里一直惦记着家里。", "delta": {"mood": -3, "health": -1, "hours": 0, "income": 0, "units": 0}, "axis": {"alone": 1, "run": 1}},
                {"label": "请家人先照看", "result": "电话里交代清楚，请家人先顶着，晚点再联系。", "delta": {"mood": -1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "help": 1}},
                {"label": "请假回去处理", "result": "请假离岗，少上一段班，课程顺延交接。", "delta": {"mood": 1, "health": 0, "hours": -2, "income": -20, "units": -2}, "axis": {"rest": 1, "help": 1}}
             ]},
            {"id": "u7", "type": "pressure", "period": "evening_peak", "time": "17:20",
             "cause": "论文或备课明天要用，今晚要改完。",
             "options": [
                {"label": "留下来赶完", "result": "加班收尾，身体透支一截。", "delta": {"mood": -2, "health": -4, "hours": 2.0, "income": 0, "units": 2}, "axis": {"run": 1, "rush": 1}},
                {"label": "按自己节奏交", "result": "不被节点推着走，能交多少交多少。", "delta": {"mood": 0, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "沟通分部分担", "result": "说明进度，请协调人手分担。", "delta": {"mood": 1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1}}
             ]},
            {"id": "u8", "type": "rule", "period": "forenoon", "time": "10:10",
             "cause": "为省事，成绩可以先登后补，教案记录可以简化。",
             "options": [
                {"label": "守规按流程", "result": "按流程办理记录，慢一点，心里踏实。", "delta": {"mood": 1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "rest": 1}},
                {"label": "先登后补", "result": "省了手续，也埋了成绩不清的隐患。", "delta": {"mood": -1, "health": -1, "hours": 0, "income": 2, "units": 0}, "axis": {"rush": 1, "alone": 1}},
                {"label": "不违规前提下从简", "result": "在守规矩的范围内把记录简化。", "delta": {"mood": 0, "health": 0, "hours": 0, "income": 1, "units": 0}, "axis": {"alone": 1}}
             ]},
            {"id": "u9", "type": "leisure", "period": "noon", "time": "12:40",
             "cause": "午休这段时间怎么安排？",
             "options": [
                {"label": "办公室歇会儿", "result": "闭目养神，腰背松下来。", "delta": {"mood": 4, "health": 3, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "提前备下午课", "result": "多整理下午课件，坐得更久。", "delta": {"mood": -1, "health": -2, "hours": 0.5, "income": 0, "units": 1}, "axis": {"run": 1}},
                {"label": "下楼走走", "result": "出去透透气，活动一下。", "delta": {"mood": 3, "health": 2, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}}
             ]},
            {"id": "u10", "type": "overtime", "period": "evening", "time": "18:00",
             "cause": "手头还有尾事，要不要留下来加班？",
             "options": [
                {"label": "到点下班", "result": "按点走人，明天再收尾。", "delta": {"mood": 0, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "留下加班，记作调休", "result": "尾事赶完，这段工时记作调休、不另发现金，身体更累。", "delta": {"mood": -2, "health": -4, "hours": 2.0, "income": 0, "units": 2}, "axis": {"run": 1}},
                {"label": "留下加班，申请计发", "result": "尾事赶完，这段按加班计发（1.5 倍时薪），身体更累。", "delta": {"mood": -2, "health": -4, "hours": 2.0, "income": 0, "units": 2, "otPay": True}, "axis": {"run": 1}}
             ]},
            {"id": "u11", "type": "rest", "period": "noon", "time": "12:50",
             "cause": "午休这一阵，办公室和走廊都空着，你怎么歇？",
             "options": [
                {"label": "办公室眯一会儿", "result": "闭目养神，嗓子和腰松下来一截。", "delta": {"mood": 2, "health": 2, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "走廊站着透气", "result": "出去接杯水、走两步，肩颈活动开。", "delta": {"mood": 1, "health": 1, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "不歇接着改论文", "result": "赶着把论文清完，久坐又紧了一截。", "delta": {"mood": -1, "health": -2, "hours": 0, "income": 0, "units": 1}, "axis": {"run": 1, "alone": 1}}
             ]},
            {"id": "u12", "type": "leisure", "period": "night", "time": "21:30",
             "cause": "离开学校，楼道已经安静，这一晚怎么安排？",
             "options": [
                {"label": "回家吃饭早点休息", "result": "到家简单做点吃的，收拾完躺下，脑子松下来。", "delta": {"mood": 2, "health": 2, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "约同事小聚", "result": "跟同事出去吃了顿、聊了聊，心情舒展。", "delta": {"mood": 1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "help": 1}},
                {"label": "回去理明天教案", "result": "回家又翻了翻没备完的课，心里记着待办。", "delta": {"mood": -1, "health": -1, "hours": 0, "income": 0, "units": 0}, "axis": {"run": 1}}
             ]}
        ]
    },

    # ==================== 16. 种粮农户（纯计件 · 凌晨早班 · 本地扎根下沉） ====================
    {
        "id": "grain_farmer",
        "name": "种粮农户",
        "cat": "5-01",
        "pay": {"model": "piece", "unitName": "亩", "perUnit": 12, "baseUnits": 10,
                "baseHours": 10, "baseIncome": 120, "deduct": 0},
        "persona": [
            {"role": "种粮农户 · 男 · 45 岁 · 乡村", "sub": "务农 · 初中 · 已婚 · 两个孩子 · 与家人同住",
             "tags": [["stat", "统计：性别/年龄/区域/城乡/教育"], ["prob", "概率：婚姻/子女"], ["scene", "情景：农事/天时/事件"]]},
            {"role": "种粮农户 · 女 · 38 岁 · 乡村", "sub": "务农兼零工 · 初中 · 已婚 · 一个子女 · 与家人同住",
             "tags": [["stat", "统计：性别/年龄/区域/城乡"], ["prob", "概率：婚姻/子女"], ["scene", "情景：农事/天时/事件"]]}
        ],
        "baseline": {
            "health": 62, "mood": 62, "hours": 10.0, "income": 120, "units": 10, "deliver": "管护 10 亩田",
            "subHealth": "户外重体力，腰背和腿偏累", "subMood": "靠天吃饭，有活干心里踏实",
            "incomeSub": "计件 0 起累计，约 ¥12/亩当日折算", "hoursSub": "天亮下地、日头偏西收工", "deliverSub": "管护 10 亩田",
            "ordersJ": "亩数中位", "hoursJ": "长于标准坐班", "incomeJ": "务农计件区间", "deliverJ": "农活平稳",
            "conclude": "在岗约 10 小时，管护亩数处于中位；收入按亩从 0 累计，当天农事跟着天时和节令走，户外消耗不小。",
            "eval": "一天在田埂、地头和晒场之间来回，播种除草、灌溉收割看天吃饭；现金收入靠一茬一茬攒，年景好坏直接影响收成。"
        },
        "profile": {
            "workForm": "田间劳作", "coopDensity": "低", "coopForm": "邻里换工互助", "lunch": "地头、自家饭桌",
            "pressure": "天时、旱涝与收成", "social": "邻里、农资站", "bodyLoad": "户外重体力"
        },
        "voices": {
            "help": {"name": "肯搭把手的庄稼人", "sentence": "邻里忙不过来你帮着犁一垄、收一茬，换工互助，大家互相照应。", "soul": "你替邻里扛的这一垄，哪天农忙了谁来搭你一把手？", "line": "忙时你帮邻里犁一垄、收一茬，{units} 亩里有一垄是替旁人分担的；庄稼人的人情，农忙时节才见真心。"},
            "talk": {"name": "先把话说开的人", "sentence": "地界和用水有了纠葛，你先把道理讲清楚，把争执换成商量。", "soul": "这一季的顺，是商量出来的，还是天时本来就帮忙？", "line": "地界用水有了纠葛，你先把话说开，{units} 亩的农事是你一句句商量着来的。"},
            "run": {"name": "跟着节令走的人", "sentence": "你把节奏压在农时和亩数上，一茬接一茬往前赶。", "soul": "赶出来的这些亩，换成了收成，还是被累掉的那把力气？", "line": "今天下地 {hours} 小时、管护 {units} 亩，节奏压在农时和亩数上，一茬接一茬往前赶。"},
            "rest": {"name": "累得住也歇得住的人", "sentence": "日头最毒的那阵你肯在地头歇口气，没把连轴干当成铁打的。", "soul": "这片刻歇着，是偷懒，还是腰腿在求你别再硬扛？", "line": "日头最毒那阵你肯在地头歇口气，{units} 亩没有硬扛满，状态还收得住。"},
            "neutral": {"name": "忙完一天的庄稼人", "sentence": "按节令把今天的农活做完，不疾不徐。", "soul": "你侍弄过的这些田，在多少账本上只是一季收成？", "line": "按节令做完今天 {units} 亩，不疾不徐，和村里多数务农人的一天差不多。"}
        },
        "events": {
            "pool": {
                "action": ["整地播种", "施肥除草", "灌溉浇水", "收割晾晒", "翻地扶苗", "喷洒管护"],
                "place": ["自家田", "地头", "水渠边", "晒场", "菜园", "村道"],
                "env": ["太阳晒着", "天有点闷", "风不大", "清早有露水", "天色擦黑", "田埂有点湿"],
                "body": ["腰背发酸", "腿脚发沉", "精神尚可", "手臂发酸", "脑子清楚"],
                "pos": ["苗情长势不错", "邻里搭了把手", "天公作美没下雨", "一茬收得顺当", "田里没遭虫", "灌溉赶得及时"],
                "neg": ["天干缺水", "雨后田泥陷脚", "苗被虫咬了", "日头太晒", "农具出了毛病", "邻田起了纠纷"]
            },
            "slots": {
                "wake": [
                    {"tpl": "天还没亮透就起，收拾农具准备下地。", "polarity": "neutral"},
                    {"tpl": "就着早饭垫一口，天边刚泛白。", "polarity": "neutral"},
                    {"tpl": "{pos}", "polarity": "pos"},
                    {"tpl": "到地头先{action}，看了眼今天的苗情。", "polarity": "neutral"},
                    {"tpl": "手机弹出天气，{env}。", "polarity": "neutral"},
                    {"tpl": "起得太早，下地还有点发懵，先喝了口水。", "polarity": "neg", "delta": {"health": -2}}
                ],
                "morning_peak": [
                    {"tpl": "趁清早凉快，地里先忙一茬。", "polarity": "neutral"},
                    {"tpl": "{place}，你{action}。", "polarity": "neutral"},
                    {"tpl": "邻里在田那头招呼，说了说今年的苗。", "polarity": "neutral"},
                    {"tpl": "露水打湿了裤脚，先放下茬活。", "polarity": "neutral"},
                    {"tpl": "邻田一垄苗被压了，得去理一理。", "polarity": "neg"},
                    {"tpl": "{pos}", "polarity": "pos"}
                ],
                "forenoon": [
                    {"tpl": "接着除草施肥，一垄一垄往前推。", "polarity": "neutral"},
                    {"tpl": "去水渠边看了看浇水的情况。", "polarity": "neutral"},
                    {"tpl": "{place}，你{action}。", "polarity": "neutral"},
                    {"tpl": "苗情要再核对一遍，怕有缺株。", "polarity": "neutral"},
                    {"tpl": "{pos}", "polarity": "pos"},
                    {"tpl": "一片苗被虫咬，得补管护。", "polarity": "neg"}
                ],
                "noon": [
                    {"tpl": "地头歇晌，就着自带的饭吃一口。", "polarity": "neutral"},
                    {"tpl": "坐下缓了会儿，{body}。", "polarity": "neutral"},
                    {"tpl": "没顾上歇，又催着去浇一块田。", "polarity": "neg"},
                    {"tpl": "{pos}", "polarity": "pos"},
                    {"tpl": "翻了翻手机，回了条家里消息。", "polarity": "neutral"},
                    {"tpl": "把上午没收完的垄先归整。", "polarity": "neutral"}
                ],
                "afternoon_low": [
                    {"tpl": "按节令补下午的农活，又忙活一茬。", "polarity": "neutral"},
                    {"tpl": "接到农资站电话，记了下采购。", "polarity": "neutral"},
                    {"tpl": "{place}翻地扶苗，{body}。", "polarity": "neutral"},
                    {"tpl": "邻里田边压了道，帮忙挪一挪。", "polarity": "neutral"},
                    {"tpl": "{pos}", "polarity": "pos"},
                    {"tpl": "一块地复核对不上苗数，翻记录找。", "polarity": "neg"}
                ],
                "evening_peak": [
                    {"tpl": "收工前汇总当天管护亩数，盘算收成。", "polarity": "neutral"},
                    {"tpl": "邻里请教一句田间怎么管。", "polarity": "neutral"},
                    {"tpl": "{pos}", "polarity": "pos"},
                    {"tpl": "日头偏西，还有一块田没收尾。", "polarity": "neg"},
                    {"tpl": "临近天黑，又补来一段农活。", "polarity": "neutral"},
                    {"tpl": "把没收完的垄先收好。", "polarity": "neutral"}
                ],
                "evening": [
                    {"tpl": "趁着天光还亮，把最后一垄干完。", "polarity": "neutral"},
                    {"tpl": "晒场收完粮，清点今日亩数。", "polarity": "neutral"},
                    {"tpl": "邻里请教一句田间的事。", "polarity": "neutral"},
                    {"tpl": "把农具先收拾归位。", "polarity": "neutral"},
                    {"tpl": "核对当天亩数，准备歇下。", "polarity": "neutral"},
                    {"tpl": "{env}，裹了裹外套。", "polarity": "neutral"}
                ],
                "night": [
                    {"tpl": "看了眼当日管护亩数，盘算下一茬种什么。", "polarity": "neutral"},
                    {"tpl": "忙了一天，腰腿发酸，揉了揉。", "polarity": "neg", "delta": {"health": -2}},
                    {"tpl": "到家放下农具，松了口气。", "polarity": "neutral", "ctx": "life"},
                    {"tpl": "做饭或热了点剩菜，慢慢吃。", "polarity": "neutral", "ctx": "life"},
                    {"tpl": "给家里回了条消息，说已收工。", "polarity": "neutral", "ctx": "life"}
                ],
                "bedtime": [
                    {"tpl": "洗漱完躺下，脑子里还过了过明天的农活。", "polarity": "neutral"},
                    {"tpl": "刷了会儿手机，眼皮慢慢沉下来。", "polarity": "neutral"},
                    {"tpl": "把明天要带的农具和水壶备好。", "polarity": "neutral"},
                    {"tpl": "想起白天一片遭虫的苗，心里记挂着。", "polarity": "neg"},
                    {"tpl": "定好闹钟，关灯躺下。", "polarity": "neutral"}
                ],
                "off": [
                    {"stage": "commute", "t": "扛着农具顺着田埂往村里走，地里慢慢暗下来。"},
                    {"stage": "commute", "t": "路边小店买了点吃的，盘算晚上做点什么。"},
                    {"stage": "home", "t": "回到院里，把农具和草帽挂好。"},
                    {"stage": "home", "t": "到家放下农具，松了口气。"},
                    {"stage": "home", "t": "做饭或热了点剩菜，慢慢吃。"},
                    {"stage": "home", "t": "冲掉一天的汗和泥，坐下缓了一会儿。"},
                    {"stage": "bed", "t": "给家里报了声平安，躺下揉了揉腿。"},
                    {"stage": "bed", "t": "洗完澡定好闹钟，把明天要干的农活列好。"}
                ]
            }
        },
        "mod": [
            {"tpl": "苗情长势不错，一茬接一茬。", "polarity": "pos", "cause": False, "mood": 4, "health": 1, "level": "scene"},
            {"tpl": "邻里搭了把手，少忙一趟。", "polarity": "pos", "cause": False, "mood": 3, "health": 0, "level": "scene"},
            {"tpl": "当天农活提前做完，节奏从容。", "polarity": "pos", "cause": False, "mood": 3, "health": 1, "level": "scene"},
            {"tpl": "天气帮了忙，没淋着雨。", "polarity": "pos", "cause": False, "mood": 2, "health": 0, "level": "scene"},
            {"tpl": "灌溉及时，苗没受旱。", "polarity": "pos", "cause": False, "mood": 2, "health": 0, "level": "scene"},
            {"tpl": "天干缺水，心里着急。", "polarity": "neg", "cause": True, "mood": -5, "health": -1, "level": "scene"},
            {"tpl": "苗被虫咬，得退回补管护。", "polarity": "neg", "cause": True, "mood": -4, "health": -1, "level": "scene"},
            {"tpl": "复核对不上苗数，翻记录核对了一阵。", "polarity": "neg", "cause": True, "mood": -3, "health": -1, "level": "scene"},
            {"tpl": "忙了一天，腰背和腿发僵。", "polarity": "neg", "cause": True, "mood": 0, "health": -3, "level": "scene"},
            {"tpl": "农具出毛病，耽误出活。", "polarity": "neg", "cause": True, "mood": -3, "health": -1, "level": "scene"},
            {"tpl": "顺手整理了田垄和农具。", "polarity": "neutral", "cause": False, "mood": 0, "health": 0, "level": "scene"},
            {"tpl": "记了一笔当天管护亩数。", "polarity": "neutral", "cause": False, "mood": 0, "health": 0, "level": "scene"},
            {"tpl": "和邻里对了下下一茬的安排。", "polarity": "neutral", "cause": False, "mood": 0, "health": 0, "level": "scene"},
            {"tpl": "一片缺株被退回，计件扣了几块。", "polarity": "neg", "cause": True, "mood": -2, "health": 0, "income": -4, "level": "scene"}
        ],
        "decisions": [
            {"id": "g1", "type": "task_conflict", "period": "noon", "time": "11:50",
             "cause": "两块地同时要管，人手只有自己，先忙哪一边都有耽误。",
             "options": [
                {"label": "先管近的一块", "result": "近块先清掉，远块压后，自己手上紧一截。", "delta": {"mood": -4, "health": -2, "hours": 0, "income": 0, "units": 0}, "axis": {"rush": 1, "alone": 1}},
                {"label": "两块都接着干", "result": "两头兼顾，亩数都慢一截，人也更累。", "delta": {"mood": -8, "health": -5, "hours": 0, "income": 0, "units": 0}, "axis": {"alone": 1}},
                {"label": "和邻里商量换工", "result": "沟通两地块先后，按节令换工互助。", "delta": {"mood": -2, "health": -1, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "help": 1}}
             ]},
            {"id": "g2", "type": "solo", "period": "afternoon_low", "time": "15:00",
             "cause": "下午要赶自己这块田的农活，旁边没人替，要不要加快抢工。",
             "options": [
                {"label": "按自己节奏干", "result": "不抢工，先保苗情，亩数稳一点。", "delta": {"mood": -1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"alone": 1, "rest": 1}},
                {"label": "加快抢几亩", "result": "手底下赶起来，多管护几亩，人也更累。", "delta": {"mood": -2, "health": -3, "hours": 0.6, "income": 0, "units": 4}, "axis": {"run": 1, "rush": 1}},
                {"label": "稳一垄是一垄", "result": "不贪快，先把苗管好，出错了再补更亏。", "delta": {"mood": 0, "health": -1, "hours": 0.3, "income": 0, "units": 1}, "axis": {"alone": 1}}
             ]},
            {"id": "g3", "type": "fault", "period": "evening_peak", "time": "18:10",
             "cause": "临近收工，一垄苗管护不到位/被虫咬，要返工补管。",
             "options": [
                {"label": "留下来返工管好", "result": "停下来把苗补管好，耽误了收工时间。", "delta": {"mood": -2, "health": -2, "hours": 0.5, "income": -4, "units": 0}, "axis": {"rush": 1}},
                {"label": "找邻里一起核对", "result": "请旁边邻里帮忙对照苗情，等人搭把手。", "delta": {"mood": -2, "health": -1, "hours": 0.3, "income": -2, "units": 0}, "axis": {"talk": 1, "help": 1}},
                {"label": "先收着明天再补", "result": "手头农活先记下，明天下地再处理。", "delta": {"mood": -3, "health": -2, "hours": 0, "income": -3, "units": 0}, "axis": {"alone": 1}}
             ]},
            {"id": "g4", "type": "health", "period": "forenoon", "time": "10:30",
             "cause": "一上午弯腰劳作，腰腿发酸，还撑得住，但状态往下掉。",
             "options": [
                {"label": "咬牙接着干", "result": "带病坚持下地，硬撑着赶亩数，身体又掉一截。", "delta": {"mood": -2, "health": -6, "hours": 0, "income": 0, "units": 1}, "axis": {"alone": 1, "run": 1}},
                {"label": "地头歇会儿缓一缓", "result": "停下来活动一下、喝口水，缓一阵再干。", "delta": {"mood": 1, "health": 2, "hours": 0, "income": 0, "units": -1}, "axis": {"rest": 1}},
                {"label": "和邻里说慢点来", "result": "说明身体情况，先安排轻一点的农活。", "delta": {"mood": 0, "health": 1, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "help": 1}}
             ]},
            {"id": "g5", "type": "family", "period": "morning_peak", "time": "08:40",
             "cause": "家里来电话，老人或孩子有点事，需要你回去一趟。",
             "options": [
                {"label": "先干完上午再回", "result": "挂了电话继续下地，心里一直惦记着家里。", "delta": {"mood": -3, "health": -1, "hours": 0, "income": 0, "units": 0}, "axis": {"alone": 1, "run": 1}},
                {"label": "请家人先照看", "result": "电话里交代清楚，请家人先顶着，晚点再联系。", "delta": {"mood": -1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "help": 1}},
                {"label": "请假回去处理", "result": "当天提前离岗回家，少干一段，亩数也落下一截。", "delta": {"mood": 1, "health": 0, "hours": -2, "income": 0, "units": -3}, "axis": {"rest": 1, "help": 1}}
             ]},
            {"id": "g6", "type": "pressure", "period": "evening_peak", "time": "18:30",
             "cause": "节令催得紧，这一茬必须赶在雨前收完，亩数一个劲往前赶。",
             "options": [
                {"label": "跟着冲一波亩数", "result": "多赶晚市尾茬冲进度，身体透支一截。", "delta": {"mood": -2, "health": -5, "hours": 2.0, "income": 0, "units": 5}, "axis": {"run": 1, "rush": 1}},
                {"label": "按自己节奏来", "result": "不被节令推着走，干到自己的量就收。", "delta": {"mood": 0, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "和邻里说明状态", "result": "沟通今天身体和节奏，不硬扛着冲。", "delta": {"mood": 1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1}}
             ]},
            {"id": "g7", "type": "rule", "period": "noon", "time": "12:20",
             "cause": "为省事，地界和用水可以先将就，记录可以简化。",
             "options": [
                {"label": "按规矩办清楚", "result": "按规程划界、记清账，慢几分，心里踏实。", "delta": {"mood": 1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "rest": 1}},
                {"label": "先将就过去", "result": "省了点工夫，也埋了地界不清的隐患。", "delta": {"mood": -1, "health": -2, "hours": 0, "income": 2, "units": 0}, "axis": {"rush": 1, "alone": 1}},
                {"label": "看情况再决定", "result": "先判断这块地影响面，自己心里留着分寸。", "delta": {"mood": 0, "health": -1, "hours": 0, "income": 1, "units": 0}, "axis": {"alone": 1}}
             ]},
            {"id": "g8", "type": "leisure", "period": "afternoon_low", "time": "15:30",
             "cause": "下午一阵农活不多，这段时间可以自己安排。",
             "options": [
                {"label": "地头歇会儿喘口气", "result": "站一站、喝口水，身体缓过来一些。", "delta": {"mood": 4, "health": 3, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "提前多干一茬", "result": "提前忙活一茬待管的田，人也多忙一阵。", "delta": {"mood": -1, "health": -3, "hours": 0.6, "income": 0, "units": 4}, "axis": {"run": 1}},
                {"label": "把田垄归整一遍", "result": "把零散田垄归整一遍，不多不少。", "delta": {"mood": 1, "health": -1, "hours": 0.8, "income": 0, "units": 2}, "axis": {"run": 0.5}}
             ]},
            {"id": "g9", "type": "overtime", "period": "evening_peak", "time": "19:10",
             "cause": "手上还有收尾农活，要不要留下来再加一段。",
             "options": [
                {"label": "到点收工", "result": "按点回家，明天再干。", "delta": {"mood": 0, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "再加两小时", "result": "多赶一茬收尾农活，多结几亩，身体透支一截。", "delta": {"mood": -2, "health": -5, "hours": 2.0, "income": 0, "units": 5}, "axis": {"run": 1}},
                {"label": "帮邻里收一垄", "result": "顺路替疲惫的邻里收一垄，对方记了人情，自己多忙一阵。", "delta": {"mood": 5, "health": -2, "hours": 0.5, "income": 0, "units": 2}, "axis": {"help": 1}}
             ]},
            {"id": "g10", "type": "rest", "period": "noon", "time": "13:10",
             "cause": "晌午难得缓口气，地头能歇的地方不多，这一阵你打算怎么歇？",
             "options": [
                {"label": "地头蹲靠十分钟", "result": "坐着补了口水，腰腿缓过来一截。", "delta": {"mood": 2, "health": 2, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "站着活动下手脚", "result": "站起来走两步，肩膀和手腕活动开。", "delta": {"mood": 1, "health": 1, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "不歇接着干", "result": "不敢停，继续干下一垄，身体又紧了一截。", "delta": {"mood": -1, "health": -2, "hours": 0, "income": 0, "units": 1}, "axis": {"run": 1, "alone": 1}}
             ]},
            {"id": "g11", "type": "leisure", "period": "night", "time": "21:30",
             "cause": "收工回到院里，天已经黑透，这一晚怎么安排？",
             "options": [
                {"label": "冲个热水澡早点躺下", "result": "洗去一天的疲惫，腰腿松下来，睡个安稳觉。", "delta": {"mood": 2, "health": 2, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "刷会儿手机再睡", "result": "躺着刷了一会儿短视频，精神头散了些，睡得晚了一点。", "delta": {"mood": 1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"alone": 1}},
                {"label": "琢磨下一茬种啥", "result": "盘算下一茬种什么、买什么种，心里有了数，躺得稍晚。", "delta": {"mood": -1, "health": -1, "hours": 0, "income": 0, "units": 0}, "axis": {"run": 1}}
             ]},
            {"id": "g12", "type": "family", "period": "evening", "time": "19:40",
             "cause": "夜里孩子或老人身体有点不适，需要你多张罗。",
             "options": [
                {"label": "先歇着明天再说", "result": "先躺下，明天再看情况，心里一直记挂。", "delta": {"mood": -3, "health": -1, "hours": 0, "income": 0, "units": 0}, "axis": {"alone": 1}},
                {"label": "招呼邻里搭把手", "result": "请邻里帮忙照应，自己先稳住家里。", "delta": {"mood": -1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "help": 1}},
                {"label": "起身去照看", "result": "起身张罗送医/买药，夜里少睡一段。", "delta": {"mood": 1, "health": -1, "hours": -1.5, "income": -15, "units": 0}, "axis": {"help": 1}}
             ]}
        ]
    },

    # ==================== 17. 家政保洁钟点工（纯计件 · 白班 · 流动型通用服务） ====================
    {
        "id": "housekeeper",
        "name": "家政保洁钟点工",
        "cat": "4-03",
        "pay": {"model": "piece", "unitName": "户", "perUnit": 45, "baseUnits": 4,
                "baseHours": 8, "baseIncome": 180, "deduct": 0},
        "persona": [
            {"role": "家政保洁 · 女 · 42 岁 · 城郊", "sub": "钟点工 · 高中/初中 · 已婚 · 一个子女 · 租房",
             "tags": [["stat", "统计：性别/年龄/区域/城乡/教育"], ["prob", "概率：婚姻/居住"], ["scene", "情景：上门清扫/验收/事件"]]},
            {"role": "搬家保洁 · 男 · 35 岁 · 城郊", "sub": "临时钟点工 · 初中 · 已婚 · 两个孩子 · 与家人同住",
             "tags": [["stat", "统计：性别/年龄/区域/城乡/教育"], ["prob", "概率：婚姻/子女"], ["scene", "情景：清扫/搬运/事件"]]}
        ],
        "baseline": {
            "health": 63, "mood": 64, "hours": 8.0, "income": 180, "units": 4, "deliver": "清扫 4 户",
            "subHealth": "弯腰擦拭搬运，腰腿和手臂偏累", "subMood": "客户认可就踏实，活儿有标准",
            "incomeSub": "计件 0 起累计，约 ¥45/户", "hoursSub": "上门时段含清扫与收纳", "deliverSub": "清扫 4 户",
            "ordersJ": "户数中位", "hoursJ": "标准工时", "incomeJ": "钟点计件区间", "deliverJ": "清扫平稳",
            "conclude": "在岗约 8 小时，清扫户数处于中位；收入按户从 0 累计，当天在客户家之间转，弯腰擦拭和搬运消耗不小。",
            "eval": "一天在客户家的厨房、客厅和阳台之间来回，擦窗拖地、整理收纳、清走垃圾；收入靠一户一户做出来，客户验收和口碑直接影响下一单。"
        },
        "profile": {
            "workForm": "上门清扫", "coopDensity": "低", "coopForm": "各户单独服务", "lunch": "路上、客户家门口",
            "pressure": "客户验收与好评", "social": "客户、家政公司", "bodyLoad": "弯腰擦拭搬运"
        },
        "voices": {
            "help": {"name": "肯搭把手的钟点工", "sentence": "客户搬不动、收拾不过来你帮着搭一手、归置一趟，大家互相体谅。", "soul": "你替客户归置的这一趟，哪天自己家乱了谁来搭把手？", "line": "忙时你帮客户搭一手、归置一趟，{units} 户里有一趟是替旁人分担的；服务里的人情，客户一句认可就够。"},
            "talk": {"name": "先把话说开的人", "sentence": "客户要求有出入，你先把清扫范围讲清楚，把误会换成商量。", "soul": "这一单的顺，是沟通换来的，还是活儿本来就好做？", "line": "客户要求有出入，你先把话说开，{units} 户的进度是你一句句商量着来的。"},
            "run": {"name": "跟着订单走的人", "sentence": "你把节奏压在户数和标准上，一户接一户往前赶。", "soul": "赶出来的这些户，换成了计件，还是被累掉的那把力气？", "line": "今天上门 {hours} 小时、清扫 {units} 户，节奏压在户数和标准上，一户接一户往前赶。"},
            "rest": {"name": "累得住也歇得住的人", "sentence": "两户之间你肯在楼道缓口气，没把连轴干当成铁打的。", "soul": "这片刻歇着，是偷懒，还是腰腿在求你别再硬扛？", "line": "两户之间你肯在楼道歇口气，{units} 户没有硬扛满，状态还收得住。"},
            "neutral": {"name": "做完一天的钟点工", "sentence": "按订单把今天的户清扫完，不疾不徐。", "soul": "你擦过的这些屋子，在多少人回家时只是一间干净的客厅？", "line": "按订单做完今天 {units} 户，不疾不徐，和城里多数钟点工的一天差不多。"}
        },
        "events": {
            "pool": {
                "action": ["擦窗拖地", "整理收纳", "厨卫清扫", "清倒垃圾", "擦桌除尘", "洗晒衣物"],
                "place": ["客户家厨房", "客厅", "卫生间", "阳台", "楼道", "客户门口"],
                "env": ["室内有点闷", "窗光进来", "客户出门了", "天色擦黑", "地板刚拖过", "柜子堆得满"],
                "body": ["腰腿发酸", "手臂发僵", "精神尚可", "肩颈发酸", "脑子清楚"],
                "pos": ["客户满意点头", "活儿一次验收过", "收纳整理顺畅", "客户递了瓶水", "客户态度客气", "厨余清得干净"],
                "neg": ["客户挑毛病", "油污太重", "杂物太多", "蹲久了腿麻", "临时加单", "物品归位找不到"]
            },
            "slots": {
                "wake": [
                    {"tpl": "早起赶第一户，收拾工具包出门。", "polarity": "neutral"},
                    {"tpl": "路上买了份早点，垫一口再干活。", "polarity": "neutral"},
                    {"tpl": "{pos}", "polarity": "pos"},
                    {"tpl": "到客户家门口先{action}，看了眼今天的订单。", "polarity": "neutral"},
                    {"tpl": "手机弹出天气，{env}。", "polarity": "neutral"},
                    {"tpl": "起得太早，上楼还有点发懵，先喝了口水。", "polarity": "neg", "delta": {"health": -2}}
                ],
                "morning_peak": [
                    {"tpl": "第一户先清扫厨卫，油烟得先清。", "polarity": "neutral"},
                    {"tpl": "{place}，你{action}。", "polarity": "neutral"},
                    {"tpl": "客户交代了今天的重点区域。", "polarity": "neutral"},
                    {"tpl": "柜子杂物多，先归置出一块地方。", "polarity": "neutral"},
                    {"tpl": "一处污渍反复擦不掉，得再处理。", "polarity": "neg"},
                    {"tpl": "{pos}", "polarity": "pos"}
                ],
                "forenoon": [
                    {"tpl": "接着擦窗拖地，一户一户往前推。", "polarity": "neutral"},
                    {"tpl": "把收纳和杂物归整到位置。", "polarity": "neutral"},
                    {"tpl": "{place}，你{action}。", "polarity": "neutral"},
                    {"tpl": "清扫前再核对一遍客户要求，怕漏项。", "polarity": "neutral"},
                    {"tpl": "{pos}", "polarity": "pos"},
                    {"tpl": "杂物堆得满，归位花了额外时间。", "polarity": "neg"}
                ],
                "noon": [
                    {"tpl": "两户之间路边吃口饭，歇一歇。", "polarity": "neutral"},
                    {"tpl": "坐下缓了会儿，{body}。", "polarity": "neutral"},
                    {"tpl": "没顾上歇，又赶去下一户。", "polarity": "neg"},
                    {"tpl": "{pos}", "polarity": "pos"},
                    {"tpl": "翻了翻手机，回了条家里消息。", "polarity": "neutral"},
                    {"tpl": "把上午没清完的户先记下。", "polarity": "neutral"}
                ],
                "afternoon_low": [
                    {"tpl": "下午按订单扫下一户，又忙活一阵。", "polarity": "neutral"},
                    {"tpl": "接到家政公司加单通知，记了下要求。", "polarity": "neutral"},
                    {"tpl": "{place}擦桌除尘，{body}。", "polarity": "neutral"},
                    {"tpl": "客户东西多，帮忙归置了一趟。", "polarity": "neutral"},
                    {"tpl": "{pos}", "polarity": "pos"},
                    {"tpl": "一户复核对不上清扫项，翻记录找。", "polarity": "neg"}
                ],
                "evening_peak": [
                    {"tpl": "收工前汇总当天清扫户数，对一下验收。", "polarity": "neutral"},
                    {"tpl": "客户问起一处整理怎么收。", "polarity": "neutral"},
                    {"tpl": "{pos}", "polarity": "pos"},
                    {"tpl": "临近天黑，还有一户没收尾。", "polarity": "neg"},
                    {"tpl": "临时又来一单，问要不要接。", "polarity": "neutral"},
                    {"tpl": "把没清完的工具先收好。", "polarity": "neutral"}
                ],
                "evening": [
                    {"tpl": "趁着天光还亮，把最后一户扫完。", "polarity": "neutral"},
                    {"tpl": "清完垃圾，清点今日户数。", "polarity": "neutral"},
                    {"tpl": "客户问起一处收纳的事。", "polarity": "neutral"},
                    {"tpl": "把工具包先收拾归位。", "polarity": "neutral"},
                    {"tpl": "核对当天户数，准备收工。", "polarity": "neutral"},
                    {"tpl": "{env}，裹了裹外套。", "polarity": "neutral"}
                ],
                "night": [
                    {"tpl": "看了眼当日清扫户数，盘算明天有没有单。", "polarity": "neutral"},
                    {"tpl": "忙了一天，腰腿发酸，揉了揉。", "polarity": "neg", "delta": {"health": -2}},
                    {"tpl": "到家放下工具包，松了口气。", "polarity": "neutral", "ctx": "life"},
                    {"tpl": "做饭或热了点剩菜，慢慢吃。", "polarity": "neutral", "ctx": "life"},
                    {"tpl": "给家里回了条消息，说已收工。", "polarity": "neutral", "ctx": "life"}
                ],
                "bedtime": [
                    {"tpl": "洗漱完躺下，脑子里还过了过明天的订单。", "polarity": "neutral"},
                    {"tpl": "刷了会儿手机，眼皮慢慢沉下来。", "polarity": "neutral"},
                    {"tpl": "把明天要带的工具和抹布备好。", "polarity": "neutral"},
                    {"tpl": "想起白天客户挑的一处毛病，心里记挂着。", "polarity": "neg"},
                    {"tpl": "定好闹钟，关灯躺下。", "polarity": "neutral"}
                ],
                "off": [
                    {"stage": "commute", "t": "拎着工具包顺着楼道往外走，身后客户家慢慢安静下来。"},
                    {"stage": "commute", "t": "路边小店吃了碗热面，胃里暖过来。"},
                    {"stage": "commute", "t": "买了点吃的，盘算晚上做点什么。"},
                    {"stage": "home", "t": "回到住处，把工具包和抹布挂好。"},
                    {"stage": "home", "t": "到家放下包，松了口气。"},
                    {"stage": "home", "t": "做饭或热了点剩菜，慢慢吃。"},
                    {"stage": "home", "t": "冲掉一天的灰和疲惫，坐下缓了一会儿。"},
                    {"stage": "bed", "t": "给家里报了声平安，躺下揉了揉腿。"},
                    {"stage": "bed", "t": "洗完澡定好闹钟，把明天要带的工具备好。"}
                ]
            }
        },
        "mod": [
            {"tpl": "客户满意点头，一户接一户。", "polarity": "pos", "cause": False, "mood": 4, "health": 1, "level": "scene"},
            {"tpl": "活儿一次验收过，少跑一趟。", "polarity": "pos", "cause": False, "mood": 3, "health": 0, "level": "scene"},
            {"tpl": "当天户数提前做完，节奏从容。", "polarity": "pos", "cause": False, "mood": 3, "health": 1, "level": "scene"},
            {"tpl": "收纳整理顺畅，没翻乱东西。", "polarity": "pos", "cause": False, "mood": 2, "health": 0, "level": "scene"},
            {"tpl": "客户态度客气，干着舒心。", "polarity": "pos", "cause": False, "mood": 2, "health": 0, "level": "scene"},
            {"tpl": "客户挑毛病，心里不痛快。", "polarity": "neg", "cause": True, "mood": -5, "health": -1, "level": "scene"},
            {"tpl": "油污太重，得退回再清一遍。", "polarity": "neg", "cause": True, "mood": -4, "health": -1, "level": "scene"},
            {"tpl": "复核对不上清扫项，翻记录核对了一阵。", "polarity": "neg", "cause": True, "mood": -3, "health": -1, "level": "scene"},
            {"tpl": "弯腰擦拭一天，腰腿和手臂发僵。", "polarity": "neg", "cause": True, "mood": 0, "health": -3, "level": "scene"},
            {"tpl": "杂物太多，耽误出活。", "polarity": "neg", "cause": True, "mood": -3, "health": -1, "level": "scene"},
            {"tpl": "顺手归置了工具和抹布。", "polarity": "neutral", "cause": False, "mood": 0, "health": 0, "level": "scene"},
            {"tpl": "记了一笔当天清扫户数。", "polarity": "neutral", "cause": False, "mood": 0, "health": 0, "level": "scene"},
            {"tpl": "和家政公司对了下一批订单。", "polarity": "neutral", "cause": False, "mood": 0, "health": 0, "level": "scene"},
            {"tpl": "一处漏清被退回，计件扣了几块。", "polarity": "neg", "cause": True, "mood": -2, "health": 0, "income": -4, "level": "scene"}
        ],
        "decisions": [
            {"id": "h1", "type": "task_conflict", "period": "noon", "time": "11:52",
             "cause": "两户同时约了上门，手头只有自己，先扫哪一户都有延误风险。",
             "options": [
                {"label": "先扫近的一户", "result": "近户先清掉，远户压后，自己手上紧一截。", "delta": {"mood": -4, "health": -2, "hours": 0, "income": 0, "units": 0}, "axis": {"rush": 1, "alone": 1}},
                {"label": "两户都接着跑", "result": "两头兼顾，户数都慢一截，人也更累。", "delta": {"mood": -8, "health": -5, "hours": 0, "income": 0, "units": 0}, "axis": {"alone": 1}},
                {"label": "和家政公司排序", "result": "沟通两户先后，按预约时间分流清扫。", "delta": {"mood": -2, "health": -1, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "help": 1}}
             ]},
            {"id": "h2", "type": "solo", "period": "afternoon_low", "time": "15:00",
             "cause": "下午要赶自己这几户的标准，旁边没人替，要不要加快抢单。",
             "options": [
                {"label": "按自己速度扫", "result": "不抢单，先保验收，户数稳一点。", "delta": {"mood": -1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"alone": 1, "rest": 1}},
                {"label": "加快抢几户", "result": "手底下赶起来，多扫几户，人也更累。", "delta": {"mood": -2, "health": -3, "hours": 0.6, "income": 0, "units": 4}, "axis": {"run": 1, "rush": 1}},
                {"label": "稳一户是一户", "result": "不贪快，先把清干净，出错了再返工更亏。", "delta": {"mood": 0, "health": -1, "hours": 0.3, "income": 0, "units": 1}, "axis": {"alone": 1}}
             ]},
            {"id": "h3", "type": "fault", "period": "evening_peak", "time": "18:20",
             "cause": "临近收工，一户清扫不到位/有漏项，客户要退回返工。",
             "options": [
                {"label": "留下来返工清好", "result": "停下来把户清干净，耽误了收工时间。", "delta": {"mood": -2, "health": -2, "hours": 0.5, "income": -4, "units": 0}, "axis": {"rush": 1}},
                {"label": "找同行一起核对", "result": "请旁边同行帮忙对照清扫项，等人搭把手。", "delta": {"mood": -2, "health": -1, "hours": 0.3, "income": -2, "units": 0}, "axis": {"talk": 1, "help": 1}},
                {"label": "先收着明天再补", "result": "手头户先记下，明天上门再复核处理。", "delta": {"mood": -3, "health": -2, "hours": 0, "income": -3, "units": 0}, "axis": {"alone": 1}}
             ]},
            {"id": "h4", "type": "health", "period": "forenoon", "time": "10:30",
             "cause": "一上午弯腰擦拭，腰腿发酸、手臂发僵，还撑得住，但状态往下掉。",
             "options": [
                {"label": "咬牙接着干", "result": "带病坚持站着，硬撑着赶户数，身体又掉一截。", "delta": {"mood": -2, "health": -6, "hours": 0, "income": 0, "units": 1}, "axis": {"alone": 1, "run": 1}},
                {"label": "楼道歇会儿缓一缓", "result": "停下来活动一下、喝口水，缓一阵再扫。", "delta": {"mood": 1, "health": 2, "hours": 0, "income": 0, "units": -1}, "axis": {"rest": 1}},
                {"label": "和公司说慢点来", "result": "说明身体情况，先安排轻一点的户。", "delta": {"mood": 0, "health": 1, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "help": 1}}
             ]},
            {"id": "h5", "type": "family", "period": "morning_peak", "time": "08:40",
             "cause": "家里来电话，老人或孩子有点事，需要你回去一趟。",
             "options": [
                {"label": "先干完上午再回", "result": "挂了电话接着扫户，心里一直惦记着家里。", "delta": {"mood": -3, "health": -1, "hours": 0, "income": 0, "units": 0}, "axis": {"alone": 1, "run": 1}},
                {"label": "请家人先照看", "result": "电话里交代清楚，请家人先顶着，晚点再联系。", "delta": {"mood": -1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "help": 1}},
                {"label": "请假回去处理", "result": "当天提前离岗回家，少扫一段，户数也落下一截。", "delta": {"mood": 1, "health": 0, "hours": -2, "income": 0, "units": -3}, "axis": {"rest": 1, "help": 1}}
             ]},
            {"id": "h6", "type": "pressure", "period": "evening_peak", "time": "18:40",
             "cause": "家政公司在催这几户的进度，好评排名一个劲往前赶。",
             "options": [
                {"label": "跟着冲一波户数", "result": "多赶晚市尾单冲排名，身体透支一截。", "delta": {"mood": -2, "health": -5, "hours": 2.0, "income": 0, "units": 5}, "axis": {"run": 1, "rush": 1}},
                {"label": "按自己节奏来", "result": "不被排名推着走，做到自己的量就收。", "delta": {"mood": 0, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "和公司说明状态", "result": "沟通今天身体和节奏，不硬扛着冲。", "delta": {"mood": 1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1}}
             ]},
            {"id": "h7", "type": "rule", "period": "noon", "time": "12:20",
             "cause": "为省事，客户家的记录可以先简记，验收项可以走过场。",
             "options": [
                {"label": "按规矩清到位", "result": "按规程清扫、记清项，慢几分，心里踏实。", "delta": {"mood": 1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "rest": 1}},
                {"label": "先混过去", "result": "省了点工夫，也埋了清不干净的隐患。", "delta": {"mood": -1, "health": -2, "hours": 0, "income": 2, "units": 0}, "axis": {"rush": 1, "alone": 1}},
                {"label": "看户再决定", "result": "先判断这户影响面，自己心里留着分寸。", "delta": {"mood": 0, "health": -1, "hours": 0, "income": 1, "units": 0}, "axis": {"alone": 1}}
             ]},
            {"id": "h8", "type": "leisure", "period": "afternoon_low", "time": "15:30",
             "cause": "下午一阵订单不多，这段时间可以自己安排。",
             "options": [
                {"label": "楼道歇会儿喘口气", "result": "站一站、喝口水，身体缓过来一些。", "delta": {"mood": 4, "health": 3, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "提前多扫一户", "result": "提前扫一户待清的房，人也多忙一阵。", "delta": {"mood": -1, "health": -3, "hours": 0.6, "income": 0, "units": 4}, "axis": {"run": 1}},
                {"label": "把工具归整一遍", "result": "把零散工具归整一遍，不多不少。", "delta": {"mood": 1, "health": -1, "hours": 0.8, "income": 0, "units": 2}, "axis": {"run": 0.5}}
             ]},
            {"id": "h9", "type": "overtime", "period": "evening_peak", "time": "19:10",
             "cause": "手上还有收尾户，公司问要不要留下来再加一段。",
             "options": [
                {"label": "到点下班", "result": "按点收工，明天再扫。", "delta": {"mood": 0, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "再加两小时班", "result": "多赶晚市尾单，多结几户，身体透支一截。", "delta": {"mood": -2, "health": -5, "hours": 2.0, "income": 0, "units": 5}, "axis": {"run": 1}},
                {"label": "帮同行扫一户", "result": "顺路替疲惫的同行扫一户，对方记了人情，自己多忙一阵。", "delta": {"mood": 5, "health": -2, "hours": 0.5, "income": 0, "units": 2}, "axis": {"help": 1}}
             ]},
            {"id": "h10", "type": "rest", "period": "noon", "time": "13:10",
             "cause": "工间难得缓口气，楼道能歇的地方不多，这一阵你打算怎么歇？",
             "options": [
                {"label": "楼道蹲靠十分钟", "result": "坐着补了口水，腰腿缓过来一截。", "delta": {"mood": 2, "health": 2, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "站着活动下手脚", "result": "站起来走两步，肩膀和手腕活动开。", "delta": {"mood": 1, "health": 1, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "不歇接着扫", "result": "不敢停，继续扫下一户，身体又紧了一截。", "delta": {"mood": -1, "health": -2, "hours": 0, "income": 0, "units": 1}, "axis": {"run": 1, "alone": 1}}
             ]},
            {"id": "h11", "type": "leisure", "period": "night", "time": "21:30",
             "cause": "收工回到住处，天已经黑透，这一晚怎么安排？",
             "options": [
                {"label": "冲个热水澡早点躺下", "result": "洗去一天的疲惫，腰腿松下来，睡个安稳觉。", "delta": {"mood": 2, "health": 2, "hours": 0, "income": 0, "units": 0}, "axis": {"rest": 1}},
                {"label": "刷会儿手机再睡", "result": "躺着刷了一会儿短视频，精神头散了些，睡得晚了一点。", "delta": {"mood": 1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"alone": 1}},
                {"label": "琢磨明天的订单", "result": "盘算明天哪户要人、什么时间到，心里有了数，躺得稍晚。", "delta": {"mood": -1, "health": -1, "hours": 0, "income": 0, "units": 0}, "axis": {"run": 1}}
             ]},
            {"id": "h12", "type": "family", "period": "evening", "time": "19:40",
             "cause": "夜里孩子或老人身体有点不适，需要你多张罗。",
             "options": [
                {"label": "先歇着明天再说", "result": "先躺下，明天再看情况，心里一直记挂。", "delta": {"mood": -3, "health": -1, "hours": 0, "income": 0, "units": 0}, "axis": {"alone": 1}},
                {"label": "招呼同行搭把手", "result": "请同行帮忙照应，自己先稳住家里。", "delta": {"mood": -1, "health": 0, "hours": 0, "income": 0, "units": 0}, "axis": {"talk": 1, "help": 1}},
                {"label": "起身去照看", "result": "起身张罗送医/买药，夜里少睡一段。", "delta": {"mood": 1, "health": -1, "hours": -1.5, "income": -15, "units": 0}, "axis": {"help": 1}}
             ]}
        ]
    }
]

def main():
    for job in JOBS:
        enrich_persona(job)
        job.setdefault("profile", {})["shift"] = SHIFT_MAP.get(job["id"], "day")
        # 应用薪酬校准覆盖表：合并 pay 数值、对齐 baseline.income
        fix = PAY_FIX.get(job["id"])
        if fix:
            job.setdefault("pay", {}).update(fix["pay"])
            job.setdefault("baseline", {})["income"] = fix["income"]
            if "incomeSub" in fix:
                job["baseline"]["incomeSub"] = fix["incomeSub"]
            if "units" in fix:
                job["baseline"]["units"] = fix["units"]
        # 注入岗位×区域三档日薪基线（二线为基准，一线/下沉按大类斜率推）
        b = job.setdefault("baseline", {})
        base = b.get("income", 0)
        slope = TIER_SLOPE.get(TIER_GROUP.get(job["id"], "life_service"), [1.0, 0.85])
        b["byTier"] = {
            "一线": round(base * slope[0]),
            "二线": base,
            "下沉": round(base * slope[1]),
        }
    with open(DB, encoding="utf-8") as f:
        db = json.load(f)
    db["jobs"] = JOBS
    with open(DB, "w", encoding="utf-8") as f:
        json.dump(db, f, ensure_ascii=False, indent=2)
    print("jobs written:", len(JOBS))

if __name__ == "__main__":
    main()
