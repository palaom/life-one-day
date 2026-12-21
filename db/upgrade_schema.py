# -*- coding: utf-8 -*-
"""一次性升级 jobs-db.json 的 schema：9 时段事件打标、决策类型池、薪酬联动口径。
jobs 字段由 build_jobs.py 维护，本脚本只更新体系部分。"""
import json, os

DB = os.path.join(os.path.dirname(__file__), "jobs-db.json")
with open(DB, encoding="utf-8") as f:
    db = json.load(f)

db["meta"]["version"] = "0.3.0"
db["meta"]["note"] = "岗位维度数据库：职业体系 + 人物维度取值域 + 合理性闸门 + 薪资模型 + 事件/决策类型池 + 数据分级。jobs 为可直接落地的完整记录。"

db["event_dims"] = {
    "slots": [
        {"id": "wake", "label": "晨起", "period": "wake"},
        {"id": "morning_peak", "label": "早高峰", "period": "morning_peak"},
        {"id": "forenoon", "label": "上午", "period": "forenoon"},
        {"id": "noon", "label": "午间", "period": "noon"},
        {"id": "afternoon_low", "label": "下午低峰", "period": "afternoon_low"},
        {"id": "evening_peak", "label": "晚高峰", "period": "evening_peak"},
        {"id": "evening", "label": "晚间", "period": "evening"},
        {"id": "night", "label": "夜间", "period": "night"},
        {"id": "bedtime", "label": "睡前", "period": "bedtime"}
    ],
    "folded": ["夜间睡眠（整段折叠）", "午休（整段折叠）"],
    "flavor": {
        "schema": "每条事件 { t, polarity, cause, tags, delta, level }",
        "polarity": ["neutral", "pos", "neg"],
        "fields": {
            "t": "事件描述（岗位×时段专属）",
            "polarity": "neutral 中性 / pos 正向 / neg 波折",
            "cause": "true 表示先有起因再进后续；中性细节可为 false",
            "tags": ["适用人群：性别/年龄/家庭/区域等条件标签"],
            "delta": "可选五维微调 {health?, mood?}",
            "level": "stat 统计 / prob 概率 / scene 情景"
        },
        "note": "中性氛围细节不改变后续走向；按岗位×时段×人群打标；单次日程同时段不重复抽取。"
    },
    "modifiers": {
        "schema": "每条修饰 { t, polarity, cause, mood, health, income, hours, level }",
        "dims": ["health 健康", "mood 心情", "income 收入", "hours 工时", "deliver 交付结果"],
        "polarity": ["pos 正向激励", "neg 状态影响", "neutral 中性"],
        "note": "小波折必须先有起因再进入选择与结果；偶发修饰合计压在 5%–10%，正向 3%–5%、波折 2%–5%。"
    },
    "decision": {
        "count": "每日从类型池随机抽 4 类，落在不同时段，跨日跨岗骨架不重样",
        "types": [
            {"type": "task_conflict", "label": "多任务时效/质量取舍"},
            {"type": "customer", "label": "顾客情绪与沟通"},
            {"type": "coop", "label": "同事协作分工"},
            {"type": "fault", "label": "设备物料故障应对"},
            {"type": "health", "label": "身体不适带病坚持（仅状态修饰，不占整天）"},
            {"type": "family", "label": "家庭插入来电"},
            {"type": "pressure", "label": "上级/班组压力"},
            {"type": "rule", "label": "规则捷径 vs 守规"},
            {"type": "leisure", "label": "低峰自主安排"},
            {"type": "overtime", "label": "加班/延长在线"}
        ],
        "structure": "{ id, type, period, time, cause, options[{ label, result, delta{health,mood,income,hours,units}, axis }] }",
        "axis": ["run-rest 多跑↔歇住", "rush-talk 硬冲↔沟通", "alone-help 自己扛↔搭把手"],
        "payLink": "选项后果按薪资模型联动：计件岗扣/加件数与单价，抽成岗扣流水与空驶，月薪岗影响工时与评分，日结岗影响当日到手。"
    },
    "deliver_types": ["单量", "件数", "营收", "服务评分", "工单完成", "产量", "桌数", "趟数"]
}

# 薪资模型补充口径来源标注
for m in db["pay_models"].values():
    m["basis"] = "基薪/工时参照国家统计局私营单位分行业年平均工资折算；加班、提成、计件、租金能耗按岗位情景叠加；个体数值为区间估算，非精确统计。"

with open(DB, "w", encoding="utf-8") as f:
    json.dump(db, f, ensure_ascii=False, indent=2)
print("schema upgraded to", db["meta"]["version"])
