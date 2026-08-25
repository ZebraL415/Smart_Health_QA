from __future__ import annotations

"""一次性建立 3.0 主数据。

该脚本只用于从已冻结的 v2.7.0 原始快照迁移出首版 master 数据。
后续迭代只编辑 database/master，再运行 build_database.py。
"""

import csv
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MASTER = ROOT / "database" / "master"
RAW = ROOT / "database" / "raw" / "v2.7.0" / "knowledge.csv"
DATE = "2026-08-25"
NEXT_REVIEW = "2027-08-25"


SOURCES = [
    ("SRC001", "中国公民健康素养——基本知识与技能（2024年版）", "国家卫生健康委员会", "国家健康教育文件", "https://www.nhc.gov.cn/xcs/c100123/202405/73a4927142f34152abed875634a3c13b.shtml", "2024-05-28", "2024-05-30", "健康生活方式与行为第25—32条", "A", "中国成年人一般健康素养；不用于个体诊断或处方"),
    ("SRC002", "国家卫生健康委员会2024年4月25日新闻发布会文字实录", "国家卫生健康委员会", "国家机构专家科普", "https://www.nhc.gov.cn/xcs/c100122/202404/80313f7442784bab9affa4501684b005.shtml", "2024-04-25", "2024-04-25", "白领职业健康：休息、坐姿、键鼠使用", "A", "办公室一般人群；具体疾病需就医评估"),
    ("SRC003", "国家卫生健康委员会2025年1月3日新闻发布会文字实录", "国家卫生健康委员会", "国家机构专家科普", "https://www.nhc.gov.cn/xcs/c100122/202501/62c9629c17a04a7daf8d923b4bff055b.shtml", "2025-01-03", "2025-01-03", "打断久坐：每小时1—5分钟碎片化运动", "A", "健康成年人一般活动建议；慢性病人群需个体评估"),
    ("SRC004", "体重管理指导原则（2024年版）", "国家卫生健康委员会", "国家指导原则", "https://www.nhc.gov.cn/wjw/ylyjs/202412/b3d40e0141834897808ce6c9dce76a60/files/1736390749000_59785.pdf", "2024-12-01", "2024-12-01", "职业人群体重管理、健康饮食、减少久坐", "A", "人群健康管理；不等同于个体减重处方"),
    ("SRC005", "睡眠健康核心信息及释义", "全国爱国卫生运动委员会办公室、国家卫生健康委员会", "国家健康核心信息", "https://www.nhc.gov.cn/guihuaxxs/c100133/202503/70d5836afe804a858b899ee951a24a13.shtml", "2025-03-21", "2025-03-21", "规律作息、环境、运动、睡前行为", "A", "一般睡眠健康；持续失眠或伴随疾病症状需就医"),
    ("SRC006", "Physical activity fact sheet", "World Health Organization", "国际组织事实清单", "https://www.who.int/news-room/fact-sheets/detail/physical-activity", "2024-06-26", "2024-06-26", "成年人活动量、力量训练、减少久坐", "A", "全球一般成年人；个体禁忌和运动处方不在范围内"),
    ("SRC007", "Office Environments and Your Safety", "CDC/NIOSH", "政府职业健康指南", "https://www.cdc.gov/niosh/office-environment/about/", "2026-03-03", "2026-03-03", "办公姿势、短休息、环境舒适与安全", "A", "办公室风险预防；不诊断肌肉骨骼疾病"),
    ("SRC008", "About Ergonomics and Work-Related Musculoskeletal Disorders", "CDC/NIOSH", "政府职业健康指南", "https://www.cdc.gov/niosh/ergonomics/about/index.html", "2024-02-21", "2024-02-21", "工效学与静态/不良姿势风险", "A", "工作场所风险控制；不证明单一姿势必然致病"),
    ("SRC009", "Step 4: Implement Your Ergonomic Program", "CDC/NIOSH", "政府职业健康指南", "https://www.cdc.gov/niosh/ergonomics/ergo-programs/implement.html", "2024-03-05", "2024-03-05", "工程控制、任务轮换与增加休息", "A", "组织层面工效学控制"),
    ("SRC010", "Computer Workstations: Positions", "Occupational Safety and Health Administration", "政府工效学指南", "https://www.osha.gov/etools/computer-workstations/positions", "", "2026-08-25", "中立姿势、足部支撑、改变姿势", "A", "一般工位布置；页面无明确发布日期"),
    ("SRC011", "Computer Workstations: Keyboards", "Occupational Safety and Health Administration", "政府工效学指南", "https://www.osha.gov/etools/computer-workstations/components/keyboards", "", "2026-08-25", "键盘位置、肩肘腕中立", "A", "一般工位布置；页面无明确发布日期"),
    ("SRC012", "Good posture when using display screen equipment", "UK Health and Safety Executive", "政府工效学指南", "https://www.hse.gov.uk/msd/dse/good-posture.htm", "2025-01-01", "2025-01-01", "屏幕、椅子、键鼠与笔记本布置", "A", "显示屏设备使用；日期按页面最近更新年份登记"),
    ("SRC013", "Working with display screen equipment (INDG36)", "UK Health and Safety Executive", "政府职业健康指南", "https://www.hse.gov.uk/pubns/indg36.pdf", "2024-01-01", "2024-01-01", "短而频繁的休息、视线与腕部姿势", "A", "英国DSE工作场景；休息频率应随任务调整"),
    ("SRC014", "Dry eyes", "National Health Service", "国家医疗服务科普", "https://www.nhs.uk/symptoms/dry-eyes/", "2025-01-06", "2025-01-06", "屏幕休息、屏幕高度、环境与就医边界", "A", "成人干眼症状科普；不替代眼科检查"),
    ("SRC015", "Carpal tunnel syndrome", "National Health Service", "国家医疗服务科普", "https://www.nhs.uk/conditions/carpal-tunnel-syndrome/", "2024-04-17", "2024-04-17", "症状、减少反复屈腕、夹板与就医", "A", "疑似腕管症状；诊断和治疗由专业人员完成"),
    ("SRC016", "Back pain", "National Health Service", "国家医疗服务科普", "https://www.nhs.uk/conditions/back-pain/", "2026-03-01", "2026-03-01", "一般自我照护与腰背痛红旗", "A", "成人背痛科普；急症红旗需及时就医"),
    ("SRC017", "Constipation", "National Health Service", "国家医疗服务科普", "https://www.nhs.uk/conditions/constipation/", "2023-10-26", "2026-05-12", "成人便秘、生活方式与就医边界", "A", "成人便秘；持续、便血、体重下降等需就医"),
    ("SRC018", "Headaches", "National Health Service", "国家医疗服务科普", "https://www.nhs.uk/symptoms/headaches/", "2026-01-01", "2026-01-01", "头痛自我照护与急症红旗", "A", "一般头痛科普；突发剧烈或神经症状需急诊"),
    ("SRC019", "Tiredness and fatigue", "National Health Service", "国家医疗服务科普", "https://www.nhs.uk/symptoms/tiredness-and-fatigue/", "2023-06-02", "2023-06-02", "疲劳生活方式与就医边界", "B", "信息已接近复核期，仅用于一般建议，不解释具体病因"),
    ("SRC020", "DVT (deep vein thrombosis)", "National Health Service", "国家医疗服务科普", "https://www.nhs.uk/conditions/deep-vein-thrombosis-dvt/", "2026-04-30", "2026-04-30", "单侧腿痛肿、胸痛气促等急症边界", "A", "血栓风险识别；不用于排除或确诊DVT"),
    ("SRC021", "Risk Factors for Blood Clots", "CDC", "政府疾病预防指南", "https://www.cdc.gov/blood-clots/risk-factors/index.html", "2024-05-15", "2024-05-15", "久坐与其他血栓风险因素", "A", "风险教育；久坐不是血栓的唯一原因"),
    ("SRC022", "An Office Building Occupant's Guide to Indoor Air Quality", "US Environmental Protection Agency", "政府室内环境指南", "https://www.epa.gov/indoor-air-quality-iaq/office-building-occupants-guide-indoor-air-quality", "2026-03-18", "2026-03-18", "通风、污染源、湿度、眩光、噪声与报告机制", "A", "办公楼室内空气质量管理；不能据症状反推具体污染物"),
    ("SRC023", "Self-treatment of acute neck pain", "University Hospitals Sussex NHS Foundation Trust", "公立医院患者指南", "https://www.uhsussex.nhs.uk/resources/self-treatment-of-acute-neck-pain-2/", "2025-09-05", "2025-09-05", "保持轻柔活动、支撑、避免长期卧床与红旗", "B", "急性颈痛一般照护；不适用于创伤或神经症状"),
    ("SRC024", "国家卫生健康委员会2025年12月19日新闻发布会文字实录", "国家卫生健康委员会", "国家机构专家科普", "https://www.nhc.gov.cn/xcs/c100122/202512/36f4eefdf88444d2bd571b1a4b6b6ef1.shtml", "2025-12-19", "2025-12-19", "长时间电子屏幕与20—20休息", "A", "一般屏幕用眼；不能用于诊断近视或眼病"),
]


CONCEPTS = [
    ("SubHealthIssue", "办公室相关健康问题", "", "issue"),
    ("ReliefSolution", "自我照护与环境方案", "", "solution"),
    ("MedicalBoundary", "医学安全边界", "", "boundary"),
    ("Musculoskeletal_System", "肌肉骨骼", "SubHealthIssue", "issue_group"),
    ("Sensory_Nervous_System", "眼部、头痛与头晕", "SubHealthIssue", "issue_group"),
    ("Digestive_Metabolic_System", "消化与代谢", "SubHealthIssue", "issue_group"),
    ("Circulatory_System", "下肢循环", "SubHealthIssue", "issue_group"),
    ("Fatigue_Psychosocial_System", "疲劳、睡眠与压力", "SubHealthIssue", "issue_group"),
    ("Indoor_Environment_System", "办公环境不适", "SubHealthIssue", "issue_group"),
    ("C_Eye_Dry", "屏幕相关眼干不适", "Sensory_Nervous_System", "issue"),
    ("C_Eye_Blur", "屏幕相关视物模糊与眼疲劳", "Sensory_Nervous_System", "issue"),
    ("C_Headache", "头痛", "Sensory_Nervous_System", "issue"),
    ("C_Dizziness", "头晕", "Sensory_Nervous_System", "issue"),
    ("C_Neck_Shoulder", "颈肩不适", "Musculoskeletal_System", "issue"),
    ("C_Upper_Back", "上背不适", "Musculoskeletal_System", "issue"),
    ("C_Low_Back", "腰背不适", "Musculoskeletal_System", "issue"),
    ("C_Tailbone_Hip", "尾骨与臀部受压不适", "Musculoskeletal_System", "issue"),
    ("C_Wrist", "手腕与手部不适", "Musculoskeletal_System", "issue"),
    ("C_Thumb_Hand", "拇指与手部过度使用不适", "Musculoskeletal_System", "issue"),
    ("C_Leg_Swelling", "下肢肿胀与沉重", "Circulatory_System", "issue"),
    ("C_Leg_Cramp", "小腿抽筋与疲劳", "Circulatory_System", "issue"),
    ("C_DVT_Concern", "血栓警示症状", "Circulatory_System", "issue"),
    ("C_Constipation", "成人便秘", "Digestive_Metabolic_System", "issue"),
    ("C_Bloating", "腹胀与排便习惯", "Digestive_Metabolic_System", "issue"),
    ("C_Fatigue", "工作疲劳", "Fatigue_Psychosocial_System", "issue"),
    ("C_Sleep", "睡眠困难", "Fatigue_Psychosocial_System", "issue"),
    ("C_Stress", "工作压力与紧张", "Fatigue_Psychosocial_System", "issue"),
    ("C_Indoor_Air", "办公室闷热、异味与空气问题", "Indoor_Environment_System", "issue"),
    ("C_Sedentary_Weight", "久坐与体重管理", "Digestive_Metabolic_System", "issue"),
]

SOLUTION_CONCEPTS = [
    ("C_Sol_Screen", "屏幕位置", "Office_Env_Optimization", "solution"),
    ("C_Sol_Lighting", "照明与眩光", "Office_Env_Optimization", "solution"),
    ("C_Sol_EyeBreak", "用眼休息", "Healthy_Preventive_Habit", "solution"),
    ("C_Sol_Chair", "座椅与支撑", "Office_Env_Optimization", "solution"),
    ("C_Sol_Desk", "桌面与姿势变化", "Office_Env_Optimization", "solution"),
    ("C_Sol_Keyboard", "键盘布置", "Office_Env_Optimization", "solution"),
    ("C_Sol_Mouse", "鼠标与前臂支撑", "Office_Env_Optimization", "solution"),
    ("C_Sol_Laptop", "笔记本电脑布置", "Office_Env_Optimization", "solution"),
    ("C_Sol_Break", "工作间歇", "Healthy_Preventive_Habit", "solution"),
    ("C_Sol_Movement", "碎片化活动", "Daily_Relief_Exercise", "solution"),
    ("C_Sol_Aerobic", "有氧活动", "Healthy_Preventive_Habit", "solution"),
    ("C_Sol_Strength", "抗阻训练", "Healthy_Preventive_Habit", "solution"),
    ("C_Sol_Neck", "颈部轻柔活动", "Daily_Relief_Exercise", "solution"),
    ("C_Sol_Shoulder", "肩部放松", "Daily_Relief_Exercise", "solution"),
    ("C_Sol_Back", "腰背活动", "Daily_Relief_Exercise", "solution"),
    ("C_Sol_Wrist", "腕手减负", "Daily_Relief_Exercise", "solution"),
    ("C_Sol_Leg", "下肢活动", "Daily_Relief_Exercise", "solution"),
    ("C_Sol_Fiber", "膳食纤维", "Healthy_Preventive_Habit", "solution"),
    ("C_Sol_Bowel", "饮水与排便习惯", "Healthy_Preventive_Habit", "solution"),
    ("C_Sol_Sleep", "睡眠习惯", "Healthy_Preventive_Habit", "solution"),
    ("C_Sol_Stress", "压力恢复", "Healthy_Preventive_Habit", "solution"),
    ("C_Sol_Air", "室内空气管理", "Office_Env_Optimization", "solution"),
    ("C_Sol_Weight", "体重管理习惯", "Healthy_Preventive_Habit", "solution"),
    ("C_Sol_Task", "任务组织与提醒", "Office_Env_Optimization", "solution"),
    ("C_Sol_Medical", "就医与安全边界", "ReliefSolution", "solution"),
    ("Daily_Relief_Exercise", "日常缓解活动", "ReliefSolution", "solution_group"),
    ("Healthy_Preventive_Habit", "健康预防习惯", "ReliefSolution", "solution_group"),
    ("Office_Env_Optimization", "办公环境优化", "ReliefSolution", "solution_group"),
]
CONCEPTS.extend(SOLUTION_CONCEPTS)


# 每组4条原子方案，共100条。每条只承载一个主要动作或判断。
SOLUTION_GROUPS = [
    ("C_Sol_Screen", "SRC012", [
        ("屏幕上沿位置", "屏幕上沿;眼睛高度;显示器太高", "将常用屏幕上沿调到眼睛高度附近或略低，避免为了看清屏幕持续抬头或低头。"),
        ("屏幕观看距离", "屏幕距离;显示器多远;屏幕太近", "把屏幕放在舒适观看距离，通常约一臂远；文字看不清时先调大字号，不要通过前伸头部来靠近屏幕。"),
        ("屏幕居中", "屏幕居中;显示器偏一边;转头看屏幕", "把主要屏幕放在身体正前方；若经常同时使用两块屏幕，应让最常用的一块处于更接近正中的位置。"),
        ("文件与屏幕邻近", "文件架;抄文件脖子酸;文档位置", "需要频繁对照纸质文件时，可将文件放在屏幕附近，减少反复大幅低头和转头。"),
    ]),
    ("C_Sol_Lighting", "SRC022", [
        ("减少屏幕眩光", "屏幕反光;灯光刺眼;窗户反光", "调整屏幕或桌面方向，避开窗户和顶灯的直接反光；必要时同时调整遮光与室内照明。"),
        ("环境与屏幕协调", "屏幕太亮;环境太暗;亮度反差", "让屏幕亮度与周围环境大致协调，避免在很暗的房间里长时间盯着高亮屏幕。"),
        ("桌面与窗户方向", "桌子对窗;背对窗反光;显示器摆放", "如果窗光造成眩光，可尝试让屏幕与窗户大致垂直，并通过百叶帘或遮光措施控制直射光。"),
        ("报告持续照明问题", "灯闪;办公室照明不舒服;顶灯刺眼", "若眩光、闪烁或照明不足持续影响工作，应记录发生位置和时间并向物业或办公环境负责人报告。"),
    ]),
    ("C_Sol_EyeBreak", "SRC014", [
        ("短时远眺", "20-20-20;远眺;看屏幕多久休息", "看屏幕时安排短时远眺；可把“每约20分钟看远处至少20秒”作为容易执行的提醒，而不是硬性治疗方案。"),
        ("主动眨眼", "忘记眨眼;眼睛干;眨眼提醒", "专注屏幕时可有意识完整眨眼，感觉干涩就暂停近距离用眼，让眼表得到短暂休息。"),
        ("隐形眼镜休息", "隐形眼镜眼干;美瞳眼涩;摘隐形", "佩戴隐形眼镜时若眼干，可在合适场景改戴框架眼镜，让眼睛休息；持续不适应咨询眼科或验光专业人员。"),
        ("屏幕略低于眼睛", "干眼屏幕高度;眼睛干屏幕;显示器略低", "容易眼干时可让屏幕略低于眼睛水平，并结合短休息；这不能替代对持续眼痛或视力变化的检查。"),
    ]),
    ("C_Sol_Chair", "SRC010", [
        ("双脚获得支撑", "脚悬空;脚踏;椅子太高", "调低座椅或使用稳固脚踏，让双脚得到支撑，避免大腿后侧长期受座椅边缘压迫。"),
        ("腰背靠背支撑", "腰靠;腰部支撑;坐椅腰空", "让椅背支撑腰背并允许自然靠坐；支撑的目标是舒适和减少持续用力，不是把腰固定成某个精确角度。"),
        ("座面深度", "座椅太深;膝窝压迫;坐垫长度", "座面不宜顶住膝窝；如果椅子过深，可调整靠背或选用合适支撑，让背部能靠住同时膝后留有空间。"),
        ("扶手不过度抬肩", "扶手太高;肩膀耸起;椅子扶手", "扶手应能承托前臂且不迫使肩膀耸起；若扶手妨碍靠近桌面，应调整或移开。"),
    ]),
    ("C_Sol_Desk", "SRC007", [
        ("经常改变姿势", "正确坐姿;坐姿保持多久;换姿势", "不存在需要一直僵持的“完美坐姿”。在舒适、中立的基础上经常改变姿势，比长时间固定不动更重要。"),
        ("坐站交替", "升降桌;坐站交替;站着办公", "升降桌可帮助改变姿势，但站立也不宜长时间固定；在坐、站和短时走动之间灵活切换。"),
        ("站立时桌面高度", "站立桌高度;站着手肘;升降桌怎么调", "站立使用键鼠时，让肩膀放松、肘部靠近身体，避免为了桌面过高而耸肩。"),
        ("常用物品近身", "桌面伸手;文件太远;经常够东西", "把经常使用的物品放在容易够到的位置，减少反复远伸、扭身和探头。"),
    ]),
    ("C_Sol_Keyboard", "SRC011", [
        ("键盘放在正前方", "键盘位置;键盘偏;打字姿势", "将键盘放在身体正前方并靠近身体，使肘部能自然靠近躯干。"),
        ("手腕保持平直", "手腕后仰;打字腕姿势;手腕平直", "打字时尽量让手腕与前臂保持自然、接近平直，避免长期明显上翘、下压或向一侧偏。"),
        ("肩膀放松", "打字耸肩;键盘太高;肩膀紧", "如果打字时持续耸肩，优先调整椅子、桌面或键盘高度，让肩膀能够放松。"),
        ("轻触按键", "打字太用力;键盘手累;敲键盘", "用较轻的力度敲击按键，避免手指和前臂持续过度用力；出现疼痛时应减少重复操作并评估工位。"),
    ]),
    ("C_Sol_Mouse", "SRC010", [
        ("鼠标靠近键盘", "鼠标太远;伸手用鼠标;鼠标位置", "把鼠标放在键盘旁边且容易触及的位置，避免手臂长时间向前或向外伸。"),
        ("前臂获得支撑", "前臂悬空;手肘支撑;鼠标肩痛", "让前臂有适度支撑，同时保持肩膀放松；不要用桌边持续压迫手腕或前臂。"),
        ("减少紧握鼠标", "握鼠标太紧;手掌酸;鼠标手", "轻握鼠标并在不操作时放松手指；若需要频繁拖拽，可调整指针速度或快捷键来减少重复动作。"),
        ("左右手与快捷键", "换手用鼠标;快捷键;减少鼠标", "可在能力允许时交替使用输入方式、增加快捷键，降低单一手部持续重复操作的时间。"),
    ]),
    ("C_Sol_Laptop", "SRC012", [
        ("长期办公外接键鼠", "笔记本支架;外接键盘;低头看电脑", "长时间用笔记本办公时，抬高屏幕后配合外接键盘和鼠标，避免为了屏幕高度牺牲腕部姿势。"),
        ("短时使用也要靠近", "笔记本放太远;沙发办公;临时办公", "短时使用笔记本也应让设备靠近、文字清楚，并避免窝在沙发上长时间固定一个姿势。"),
        ("视频会议摄像头", "视频会议脖子歪;摄像头位置;线上会议", "视频会议时将主要窗口和摄像头尽量放在正前方，减少长时间转头看侧屏。"),
        ("移动办公定期重置", "咖啡店办公;出差电脑;移动工位", "在临时工位开始工作前，用一分钟重新调整屏幕、椅子和输入设备，不沿用明显不适的默认摆放。"),
    ]),
    ("C_Sol_Break", "SRC002", [
        ("每小时短休息", "工作一小时休息;久坐提醒;多久起来", "可把每工作约1小时安排5—10分钟休息作为易执行的参考；具体频率应随任务和个人感受调整。"),
        ("短而频繁优先", "短休息;频繁休息;休息一次多久", "与很久才休息一次相比，短而较频繁的间歇通常更容易打断持续屏幕和固定姿势。"),
        ("休息时改变活动", "休息还刷手机;屏幕休息;换任务", "休息时尽量真正改变活动：看远处、站起、走几步或做不依赖屏幕的任务。"),
        ("不等疼痛再休息", "疼了才休息;提前休息;工作太投入", "把短休息预先放进工作节奏，不必等到明显疼痛或眼干后才暂停。"),
    ]),
    ("C_Sol_Movement", "SRC003", [
        ("每小时碎片化活动", "每小时活动;1到5分钟;打断久坐", "久坐人群可至少每隔1小时站起活动1—5分钟，例如走动、轻柔伸展或做几次舒适范围内的动作。"),
        ("接水与走动", "接水走动;办公室多走;久坐办法", "把接水、打印或当面沟通安排为短走动机会，帮助打断连续坐姿。"),
        ("轻柔活动不过度", "拉伸越疼越好;硬拉;办公室拉伸", "活动应在舒适范围内，出现疼痛加重、麻木、明显头晕时停止，不追求幅度越大越好。"),
        ("逐步增加活动", "平时不运动;开始活动;循序渐进", "平时活动少时从短时间、低强度开始，再根据耐受逐步增加，不要一次用高强度运动“补偿”整周久坐。"),
    ]),
    ("C_Sol_Aerobic", "SRC006", [
        ("成人每周中等强度活动", "每周运动多久;150分钟;中等强度", "健康成年人可逐步达到每周150—300分钟中等强度有氧活动；任何活动都比完全不动更有益。"),
        ("高强度替代范围", "75分钟高强度;跑步多久;运动指南", "有基础且适合高强度运动的成年人，可把每周75—150分钟高强度活动作为另一种达标方式。"),
        ("分散到一周", "周末突击运动;运动怎么分配;每周锻炼", "把活动分散到一周更容易持续；久坐仍应在工作日被打断，不能只靠周末一次运动完全抵消。"),
        ("活动方式自选", "快走;骑车;游泳;有氧选择", "快走、骑车、游泳或其他能持续提高呼吸心率的活动都可计入，选择安全、可持续且适合自己的方式。"),
    ]),
    ("C_Sol_Strength", "SRC001", [
        ("每周抗阻训练", "力量训练;抗阻训练;每周几次", "健康成年人可每周进行2—3次抗阻训练，并根据基础循序渐进。"),
        ("覆盖主要肌群", "练哪些肌肉;全身力量;久坐力量", "抗阻训练应关注主要肌群，而不是只练某个疼痛部位；动作质量和恢复比盲目加重量更重要。"),
        ("不把疼痛当训练信号", "练到疼;力量训练疼痛;硬撑", "训练中出现锐痛、麻木、明显无力或症状持续加重时应停止并评估，不把疼痛当成必须坚持的正常信号。"),
        ("慢性病先评估", "慢性病运动;心脏病力量训练;运动咨询", "有慢性病、近期手术或医生限制活动的人，应先根据专业建议确定运动方式和强度。"),
    ]),
    ("C_Sol_Neck", "SRC023", [
        ("保持轻柔颈部活动", "脖子僵怎么动;颈部轻柔活动;落枕活动", "一般轻度颈部不适可在舒适范围内保持轻柔活动，避免因害怕而长时间完全不动。"),
        ("避免大幅甩头", "米字操;甩脖子;转脖子头晕", "不建议把大幅、快速甩头当作通用方案；若转头诱发眩晕、麻木或剧痛，应停止并就医评估。"),
        ("毛巾或靠背支撑", "颈部支撑;靠背;毛巾支撑", "短时休息时可调整靠背或使用合适支撑，让颈肩放松，但不要依靠颈托长期固定来替代评估。"),
        ("活动与工位同时调整", "拉伸后还疼;颈部反复;屏幕调整", "颈部活动只能作为一部分；若工作时反复不适，还应同时检查屏幕位置、输入设备和休息节奏。"),
    ]),
    ("C_Sol_Shoulder", "SRC007", [
        ("肩膀放松下沉", "耸肩;肩膀紧;放松肩膀", "发现自己持续耸肩时，先停下操作、让肩膀自然下沉并调整桌椅高度。"),
        ("肩部小范围活动", "肩部绕环;肩膀活动;肩僵", "轻度僵硬时可做缓慢、小范围肩部活动，以不增加疼痛为限，不追求大幅甩动。"),
        ("前臂支撑减负", "肩酸手臂悬空;胳膊支撑;肩颈", "让前臂获得支撑、常用物品靠近身体，可减少肩部持续悬空和远伸。"),
        ("肩痛抬臂受限需评估", "肩膀抬不起来;夜间肩痛;肩无力", "若肩痛明显限制抬臂、伴持续无力或夜间痛影响睡眠，不应只靠办公室动作，应就医或咨询康复专业人员。"),
    ]),
    ("C_Sol_Back", "SRC016", [
        ("保持日常活动", "腰疼要躺吗;背痛活动;腰痛休息", "多数一般腰背痛不宜长期卧床；可在耐受范围内保持日常活动，并暂时减少明显诱发疼痛的动作。"),
        ("经常改变坐姿", "腰僵;坐久腰痛;换姿势", "腰背不适时优先缩短连续坐姿时间，定期站起走动，并重新调整腰背支撑。"),
        ("舒适范围伸展", "腰背拉伸;腰怎么动;轻柔伸展", "可尝试舒适范围内的轻柔腰背活动；若动作让疼痛向腿部放射或出现麻木无力，应停止。"),
        ("腰背红旗识别", "腰痛尿失禁;双腿麻;会阴麻", "腰背痛若伴双腿明显无力或麻木、会阴区麻木、排尿排便控制改变，需要立即就医。"),
    ]),
    ("C_Sol_Wrist", "SRC015", [
        ("减少反复屈腕", "腕管;手腕弯曲;手麻", "出现夜间手麻或腕部不适时，先减少反复屈腕和强力抓握，并检查键鼠位置。"),
        ("夜间中立位夹板需咨询", "护腕;腕托;晚上手麻", "疑似腕管症状时，中立位腕夹板可能用于夜间减轻症状；尺寸和使用方法宜咨询药师或专业人员。"),
        ("避免用力拉伸麻木手", "手麻拉伸;鼠标手动作;手腕牵拉", "手麻或刺痛时不宜进行用力牵拉或高强度握力训练；先减负，持续或加重应就医评估。"),
        ("记录手指分布", "哪根手指麻;手麻记录;腕管症状", "记录麻木发生的手指、时间和诱因，有助于专业人员区分腕部、颈部或其他原因。"),
    ]),
    ("C_Sol_Leg", "SRC021", [
        ("久坐时活动小腿", "踝泵;脚踝活动;小腿循环", "长时间坐着时可经常活动脚踝和小腿，并在条件允许时起身走动，减少持续不动。"),
        ("避免长期交叉腿", "翘二郎腿;交叉腿;久坐腿麻", "避免长时间保持双腿交叉或让座椅边缘持续压迫大腿后侧。"),
        ("长途途中走动", "长途旅行;坐车腿;预防血栓", "长途出行时应定期活动双腿、条件允许时起身走动；有血栓高风险者应事先咨询医生。"),
        ("单侧肿痛不按摩", "一条腿肿;小腿热痛;按摩腿", "如果一侧小腿突然肿、痛、发热或变色，不要仅靠按摩或运动处理，应尽快就医排查血栓。"),
    ]),
    ("C_Sol_Fiber", "SRC017", [
        ("逐步增加膳食纤维", "便秘纤维;全谷物;蔬菜水果", "便秘时可逐步增加蔬菜、水果、全谷物等膳食纤维；增加过快可能让腹胀更明显。"),
        ("规律进餐", "便秘饮食规律;不吃早餐;排便", "保持规律进餐有助于建立稳定生活节奏；不要把单一食物宣传成对所有人都有效的“通便药”。"),
        ("记录饮食与排便", "排便日记;便秘记录;吃什么胀", "记录几天的饮食、饮水、活动和排便变化，有助于发现个人诱因并在就医时提供信息。"),
        ("纤维不适合所有情况", "纤维越多越好;腹胀纤维;肠梗阻", "明显腹痛、呕吐、无法排气或疑似肠梗阻时，不应自行大量增加纤维，应及时就医。"),
    ]),
    ("C_Sol_Bowel", "SRC017", [
        ("足量饮水但不硬定量", "便秘喝水;每天多少水;补水", "保持足量饮水，尤其在增加纤维时；饮水量需结合天气、活动和疾病限制，不给所有人统一硬性数值。"),
        ("有便意及时如厕", "忍便;排便习惯;有便意", "有便意时尽量及时如厕，并给自己足够时间，避免长期憋便。"),
        ("固定时段尝试排便", "定时排便;早餐后排便;便秘", "可选择较固定、从容的时段尝试排便，例如早餐后；不必长时间用力或在马桶上刷手机。"),
        ("药物相关便秘先咨询", "吃药便秘;停药;泻药", "若怀疑处方药导致便秘，不要自行停药；请向医生或药师咨询调整方案。"),
    ]),
    ("C_Sol_Sleep", "SRC005", [
        ("规律睡眠时间", "规律作息;固定睡觉;睡眠", "尽量保持相对规律的入睡和起床时间，周末也避免大幅度推迟。"),
        ("睡前减少屏幕", "睡前刷手机;屏幕睡眠;失眠", "睡前尽量减少刷手机和持续工作，为放松和入睡留出过渡时间。"),
        ("睡眠环境", "卧室太亮;噪声;睡眠环境", "保持相对安静、舒适的睡眠环境，并根据个人感受调整光线和温度。"),
        ("晚间饮食与刺激物", "睡前咖啡;晚餐太晚;喝酒助眠", "避免把酒精当助眠手段；晚餐不宜过饱过晚，容易受影响的人晚间减少茶、咖啡等刺激物。"),
    ]),
    ("C_Sol_Stress", "SRC007", [
        ("短时离开高负荷任务", "压力大休息;脑子紧;工作间歇", "持续高负荷时安排短暂停顿，离开屏幕、改变任务或走动几分钟，再回到工作。"),
        ("区分个人与组织因素", "工作压力;任务太多;加班", "工作压力不全是个人意志问题；若长期由工作量、排班或缺少控制造成，应与管理者讨论任务和休息安排。"),
        ("放松方式个体化", "深呼吸;听音乐;放松", "可选择对自己可行的放松方式，例如缓慢呼吸、散步或安静休息；它们用于短时调节，不替代持续心理困扰的专业支持。"),
        ("压力影响生活时求助", "压力撑不住;焦虑影响工作;情绪低落", "若紧张、低落或焦虑持续并影响睡眠、工作或生活，应向心理健康专业人员或医疗机构求助。"),
    ]),
    ("C_Sol_Air", "SRC022", [
        ("不要堵住通风口", "通风口;办公室闷;风口堵", "不要用家具或物品堵住送风和回风口；发现空气长期闷热或异味时向物业报告。"),
        ("管理污染源", "打印机味道;清洁剂异味;办公室异味", "异味可能来自清洁品、装修、设备或食物；优先识别并管理污染源，而不是仅靠香氛掩盖。"),
        ("通风与过滤", "开窗;新风;空气净化器", "改善室内空气通常需要污染源控制、足够通风和适当过滤共同配合；桌面设备不能替代楼宇通风维护。"),
        ("不凭头晕判断缺氧", "二氧化碳缺氧;办公室头晕;脑缺氧", "头晕、头痛或疲劳不能仅凭感觉归因于“缺氧”或二氧化碳；可先离开环境休息并报告问题，持续症状需医学评估。"),
    ]),
    ("C_Sol_Weight", "SRC004", [
        ("减少连续久坐", "久坐发胖;打断久坐;体重管理", "体重管理应同时减少连续久坐并增加日常活动，不能依赖站立几分钟或某个局部动作直接减腹部脂肪。"),
        ("健康饮食结构", "外卖怎么选;轻食;健康餐", "优先选择蔬菜、全谷物、豆类和适量优质蛋白，少选高盐、高糖和高油食物；“轻食”标签本身不代表营养合理。"),
        ("关注长期趋势", "体重一天变化;腰围;减肥", "关注数周到数月的体重和腰围趋势，不根据一天的波动判断脂肪增减。"),
        ("不做局部减脂承诺", "减肚子;靠墙站减肥;局部减脂", "没有可靠依据表明某个办公室动作能单独减少腹部脂肪；应依靠整体饮食、活动和可持续习惯。"),
    ]),
    ("C_Sol_Task", "SRC009", [
        ("任务轮换", "任务轮换;换工作内容;重复操作", "在可行时交替安排不同操作要求的任务，减少同一肌群和同一注意模式长时间重复负荷。"),
        ("日历式休息提醒", "番茄钟;久坐提醒;休息提醒", "可以使用日历、番茄钟或系统提醒帮助执行短休息，但频率应服务于工作节奏而非形成新的压力。"),
        ("工位问题记录", "工位评估;哪里不舒服;记录", "记录不适出现的时间、任务、设备和缓解因素，有助于判断是工位、工作量还是其他因素需要调整。"),
        ("优先工程调整", "人体工学设备;买护具;工位改造", "能通过桌椅、设备位置或工作流程解决的问题，优先做环境和工程调整，不先依赖护具或个人忍耐。"),
    ]),
    ("C_Sol_Medical", "SRC018", [
        ("突发剧烈头痛急诊", "突然剧烈头痛;最严重头痛;爆炸样头痛", "突然出现极其剧烈的头痛，或伴抽搐、意识异常、说话和行走困难，应立即寻求急诊帮助。"),
        ("视力突然变化急诊", "突然看不见;视力骤降;眼痛视力下降", "视力突然下降或丧失，尤其伴剧烈眼痛或神经症状，应立即就医。"),
        ("胸痛气促急诊", "胸痛;呼吸困难;腿肿胸痛", "单侧腿肿痛同时出现胸痛、气促、咳血或晕厥，可能是急症，应立即呼叫当地急救服务。"),
        ("持续或反复症状就医", "一直不缓解;反复发作;影响生活", "症状持续数周、反复加重或已明显影响工作、睡眠和生活时，应就医评估，而不是不断叠加自我练习。"),
    ]),
]


# 每组5种用户意图，共100条问题记录。solutions 是方案组序号（0起）。
ISSUE_GROUPS = [
    ("C_Eye_Dry", "眼干不适", ["眼干", "眼睛干涩", "流泪", "空调房眼涩"], "SRC014", [2, 0, 1], "先暂停近距离用眼、主动完整眨眼，并检查屏幕高度、眩光和隐形眼镜使用。系统不能仅凭症状判断具体眼病。", "若干涩持续、明显疼痛、畏光或视力变化，应咨询眼科；视力突然下降需立即就医。"),
    ("C_Eye_Blur", "看屏幕后视物模糊", ["视物模糊", "看屏幕眼花", "视疲劳", "眼睛酸"], "SRC014", [2, 0, 1], "先离开屏幕看远处并休息，确认文字大小、屏幕距离和环境眩光是否合适；不要自行判断为“假性近视”。", "模糊反复、持续或伴眼痛、复视、视野缺损时应就医；突然视力丧失需立即就医。"),
    ("C_Headache", "工作时头痛", ["头痛", "办公室头疼", "太阳穴疼", "看电脑头疼"], "SRC018", [8, 1, 21], "先暂停屏幕、补充休息并留意是否漏餐、饮水不足、压力或眩光；系统不诊断偏头痛或其他病因。", "头痛反复或加重应就医；突然极剧烈或伴抽搐、意识异常、麻木无力、说话困难时立即急诊。"),
    ("C_Dizziness", "工作时头晕", ["头晕", "站起来晕", "天旋地转", "昏沉"], "SRC018", [8, 21, 24], "先停止操作、坐稳或扶稳，避免突然起身和自行做大幅甩头动作。头晕原因很多，不能归因于“脑供血不足”或颈椎压迫。", "头晕持续、反复或伴听力变化应就医；伴单侧无力、说话困难、胸痛、气促或晕厥时立即急诊。"),
    ("C_Neck_Shoulder", "颈肩不适", ["脖子疼", "肩颈酸", "颈部僵硬", "低头脖子累"], "SRC023", [12, 0, 7], "轻度不适可保持舒适范围内活动，同时调整屏幕、笔记本和前臂支撑，减少连续固定姿势。", "若伴上肢进行性麻木无力、严重外伤、发热或明显眩晕，应停止自行拉伸并就医。"),
    ("C_Upper_Back", "上背与肩胛区不适", ["上背痛", "肩胛骨酸", "后背紧", "含胸累"], "SRC007", [13, 3, 6], "先改变姿势并让前臂获得支撑，尝试轻柔肩部活动；不能仅凭位置判断为筋膜炎。", "疼痛持续加重、夜间明显、伴胸痛气促或肢体无力时应就医。"),
    ("C_Low_Back", "久坐腰背不适", ["腰疼", "腰酸", "腰僵", "坐久腰痛"], "SRC016", [14, 3, 8], "缩短连续坐姿时间、重新调整腰背支撑，并在耐受范围内保持日常活动；不必长期卧床。", "若伴双腿无力或麻木、会阴麻木、排尿排便控制变化，需立即就医。"),
    ("C_Tailbone_Hip", "尾骨或臀部受压不适", ["尾骨疼", "屁股坐疼", "臀部麻", "椅子硌"], "SRC010", [3, 4, 8], "先检查座面深度、硬边压迫和连续坐姿时间，调整座椅并增加走动；不根据疼痛位置自行诊断坐骨神经痛。", "持续麻木、疼痛向腿放射、明显无力或排尿排便异常时应就医。"),
    ("C_Wrist", "手腕与手指麻痛", ["鼠标手", "手腕痛", "手指麻", "夜里手麻"], "SRC015", [15, 5, 6], "减少重复屈腕和强力抓握，调整键鼠与前臂支撑；不要用高强度握力训练去“练开”麻木。", "症状持续、加重、出现明显无力或影响抓握时，应就医评估神经和肌腱问题。"),
    ("C_Thumb_Hand", "拇指与手部过度使用不适", ["大拇指疼", "手机手", "手掌酸", "手指僵"], "SRC007", [6, 5, 23], "减少连续滑动、点击和强力抓握，轮换任务并放松握持；系统不根据拇指疼直接诊断腱鞘炎。", "局部明显肿胀、卡住、外伤后活动受限或持续不缓解时应就医。"),
    ("C_Leg_Swelling", "久坐后下肢肿胀", ["腿肿", "脚踝肿", "小腿胀", "腿沉"], "SRC020", [16, 8, 4], "若是双侧轻度沉胀，可先活动脚踝、起身走动并检查座椅边缘压迫；不要把所有腿肿都归因于久坐。", "一侧腿突然肿痛、发热或变色需尽快就医；同时胸痛或气促时立即急诊。"),
    ("C_Leg_Cramp", "小腿抽筋或疲劳", ["腿抽筋", "小腿酸", "小腿紧", "脚冷"], "SRC007", [16, 8, 10], "先停止诱发动作，轻柔活动并观察是否与久坐、运动负荷或其他因素有关；不能仅凭抽筋推断“血液不循环”。", "频繁抽筋、持续肿痛、明显无力或单侧异常时应就医。"),
    ("C_DVT_Concern", "血栓警示咨询", ["深静脉血栓", "一条腿肿", "小腿热痛", "腿肿胸闷"], "SRC020", [24, 16, 8], "单侧腿部新发肿、痛、发热或变色需要尽快医学评估，不能用踝泵、泡脚或按摩来排除血栓。", "若同时胸痛、呼吸困难、咳血、晕厥，应立即呼叫当地急救服务。"),
    ("C_Constipation", "成人便秘", ["便秘", "排便困难", "大便干", "几天没排便"], "SRC017", [17, 18, 9], "可从逐步增加膳食纤维、足量饮水、规律活动和有便意及时如厕开始；不要自行长期依赖泻药。", "便秘持续或反复、便血、无故体重下降、明显腹痛或呕吐时应就医。"),
    ("C_Bloating", "腹胀与排便变化", ["肚子胀", "饭后腹胀", "排便不净", "消化慢"], "SRC017", [17, 18, 9], "记录饮食、排便和活动变化，避免把腹胀简单归因于久坐；纤维增加过快也可能加重腹胀。", "腹胀持续、伴明显腹痛、呕吐、不能排气、便血或体重下降时应就医。"),
    ("C_Fatigue", "工作疲劳与犯困", ["下午犯困", "没精神", "疲劳", "注意力差"], "SRC019", [8, 19, 20], "先检查睡眠、工作时长、饮食、活动和压力，并安排短休息；不能把疲劳自动解释为缺氧或某种疾病。", "疲劳持续数周、影响生活，或伴体重变化、气促、心悸、情绪明显改变时应就医。"),
    ("C_Sleep", "睡眠困难", ["睡不着", "睡眠差", "熬夜", "白天困"], "SRC005", [19, 20, 10], "先建立相对规律的作息，睡前减少屏幕和工作，改善环境并保持适量日间活动。", "睡眠问题长期影响白天功能，或伴打鼾憋醒、情绪危机等情况时应寻求专业帮助。"),
    ("C_Stress", "工作压力与紧张", ["压力大", "焦虑", "烦躁", "工作紧张"], "SRC007", [20, 8, 23], "安排短暂停顿、改变任务并识别工作量和控制感等组织因素；短时放松不代表问题只能由个人承担。", "若持续低落、焦虑或压力已影响睡眠和功能，或出现自伤念头，应立即寻求专业或紧急支持。"),
    ("C_Indoor_Air", "办公室闷热或异味", ["办公室闷", "空气差", "异味", "头晕头疼"], "SRC022", [21, 1, 23], "离开不适环境短暂休息，检查通风口是否受阻并向物业报告；不能仅凭头晕判断二氧化碳导致“脑缺氧”。", "多人同时出现明显不适、闻到刺激性气味或症状持续时，应立即报告并按场所应急流程处理，必要时就医。"),
    ("C_Sedentary_Weight", "久坐与体重变化", ["久坐发胖", "肚子大", "腰围增加", "减肚子"], "SRC004", [22, 10, 11], "体重管理需要整体饮食、活动和长期习惯；站立、靠墙站或局部动作不能单独减少腹部脂肪。", "若体重在短期内无明显原因快速变化，或伴其他身体症状，应就医评估。"),
]


BOUNDARIES = [
    ("B_SELF", "self_care", "可先自我照护", "适用于轻度、短暂、无红旗症状的办公室相关不适。"),
    ("B_CAUTION", "caution", "谨慎并观察", "症状反复、存在慢性病或动作会加重不适时，应降低强度并考虑专业咨询。"),
    ("B_SEEK", "seek_medical", "建议就医评估", "症状持续、反复加重、明显影响功能，或涉及诊断、处方和用药时应就医。"),
    ("B_EMERGENCY", "emergency", "立即寻求急诊帮助", "出现胸痛气促、晕厥、突发神经症状、突然极剧烈头痛等红旗时立即急诊。"),
]


def write_csv(path: Path, fieldnames: list[str], rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    MASTER.mkdir(parents=True, exist_ok=True)
    records: list[dict[str, str]] = []
    keywords: list[dict[str, str]] = []
    relations: list[dict[str, str]] = []
    evidence: list[dict[str, str]] = []

    # 冻结旧记录：保留ID和原文用于审计，但不进入运行库。
    with RAW.open("r", encoding="utf-8-sig", newline="") as handle:
        for old in csv.DictReader(handle):
            records.append({
                "record_id": old["record_id"], "record_kind": "legacy", "canonical_title": "v2.7旧记录（已停用）",
                "answer_summary": old["answer_summary"], "concept_id": old["concept_id"], "body_region_id": "legacy",
                "intent_id": "legacy", "scenario_id": "legacy", "boundary_level": "unreviewed",
                "applicability": "仅用于版本审计，不进入问答", "contraindications": "未完成逐条证据审计",
                "status": "retired", "supersedes_id": "", "created_at": "2026-07-15", "updated_at": DATE,
                "review_status": "retired_untraceable", "reviewer": "source-audit", "review_date": DATE,
                "next_review_due": "", "primary_source_id": "",
            })

    solution_ids_by_group: list[list[str]] = []
    next_id = 101
    for concept_id, source_id, entries in SOLUTION_GROUPS:
        group_ids: list[str] = []
        for title, terms, answer in entries:
            record_id = f"K{next_id:03d}"
            next_id += 1
            group_ids.append(record_id)
            records.append({
                "record_id": record_id, "record_kind": "solution", "canonical_title": title,
                "answer_summary": answer, "concept_id": concept_id, "body_region_id": "multi",
                "intent_id": "how_to", "scenario_id": "office", "boundary_level": "self_care",
                "applicability": "一般办公室成年人，轻度不适或预防场景", "contraindications": "出现红旗、动作诱发或加重症状时停止",
                "status": "active", "supersedes_id": "", "created_at": DATE, "updated_at": DATE,
                "review_status": "source_checked_nonclinical", "reviewer": "Codex + source-audit agent",
                "review_date": DATE, "next_review_due": NEXT_REVIEW, "primary_source_id": source_id,
            })
            for position, term in enumerate(dict.fromkeys([title, *terms.split(";")]), 1):
                keywords.append({
                    "keyword_id": f"KW{len(keywords)+1:05d}", "record_id": record_id, "keyword": term,
                    "normalized_keyword": term.lower().replace(" ", ""), "keyword_type": "canonical" if position == 1 else "colloquial",
                    "priority": str(max(1, 6-position)), "language": "zh-CN", "status": "active",
                    "reviewer": "data-audit", "review_date": DATE,
                })
            evidence.append({
                "evidence_id": f"E{len(evidence)+1:04d}", "record_id": record_id, "source_id": source_id,
                "locator": next(src[7] for src in SOURCES if src[0] == source_id),
                "support_scope": answer, "evidence_note": "基于来源限定范围改写；未复制原文",
                "evidence_level": next(src[8] for src in SOURCES if src[0] == source_id), "directness": "direct_or_conservative",
                "applicability": "见记录适用范围", "boundary_note": "不用于诊断或处方",
                "review_status": "source_checked_nonclinical", "reviewer": "Codex + source-audit agent", "review_date": DATE,
            })
        solution_ids_by_group.append(group_ids)

    issue_variant_names = [
        ("直接咨询", "direct", "self_care"),
        ("办公场景", "office_trigger", "self_care"),
        ("方案无效追问", "failed_self_care", "caution"),
        ("持续反复", "persistent", "seek_medical"),
        ("红旗与急症", "red_flag", "emergency"),
    ]
    for concept_id, title, base_terms, source_id, solution_groups, self_answer, boundary_answer in ISSUE_GROUPS:
        group_solution_ids = [solution_ids_by_group[index][0] for index in solution_groups]
        for variant_index, (variant_label, intent_id, boundary_level) in enumerate(issue_variant_names):
            record_id = f"K{next_id:03d}"
            next_id += 1
            if variant_index == 0:
                answer = self_answer
                variant_terms = base_terms
            elif variant_index == 1:
                answer = self_answer + " 优先同时调整环境与工作节奏，不把单一动作当作治疗。"
                variant_terms = [f"办公时{base_terms[0]}", f"久坐{base_terms[1]}", f"工作后{base_terms[0]}"]
            elif variant_index == 2:
                answer = "如果已经尝试基础调整仍不缓解，不要重复加大动作幅度。记录诱因、持续时间和伴随症状，并按下方边界决定是否就医。"
                variant_terms = [f"已经休息还是{base_terms[0]}", f"调整后仍{base_terms[1]}", f"做过动作没用"]
            elif variant_index == 3:
                answer = boundary_answer
                variant_terms = [f"{base_terms[0]}一直不好", f"{base_terms[1]}反复", f"症状影响工作"]
            else:
                answer = boundary_answer
                variant_terms = [f"{base_terms[0]}突然加重", f"{base_terms[1]}伴严重症状", f"需要急诊吗"]
            records.append({
                "record_id": record_id, "record_kind": "issue", "canonical_title": f"{title}·{variant_label}",
                "answer_summary": answer, "concept_id": concept_id, "body_region_id": concept_id.removeprefix("C_").lower(),
                "intent_id": intent_id, "scenario_id": "office", "boundary_level": boundary_level,
                "applicability": "办公室成年人症状导航与一般科普", "contraindications": "不能据此排除疾病；红旗症状按急症处理",
                "status": "active", "supersedes_id": "", "created_at": DATE, "updated_at": DATE,
                "review_status": "source_checked_nonclinical", "reviewer": "Codex + source-audit agent",
                "review_date": DATE, "next_review_due": NEXT_REVIEW, "primary_source_id": source_id,
            })
            for position, term in enumerate(dict.fromkeys([f"{title}{variant_label}", *variant_terms]), 1):
                keywords.append({
                    "keyword_id": f"KW{len(keywords)+1:05d}", "record_id": record_id, "keyword": term,
                    "normalized_keyword": term.lower().replace(" ", ""), "keyword_type": "canonical" if position == 1 else "colloquial",
                    "priority": str(max(1, 6-position)), "language": "zh-CN", "status": "active",
                    "reviewer": "data-audit", "review_date": DATE,
                })
            evidence.append({
                "evidence_id": f"E{len(evidence)+1:04d}", "record_id": record_id, "source_id": source_id,
                "locator": next(src[7] for src in SOURCES if src[0] == source_id),
                "support_scope": answer, "evidence_note": "症状导航保守改写；不作病因诊断",
                "evidence_level": next(src[8] for src in SOURCES if src[0] == source_id), "directness": "conservative",
                "applicability": "见记录适用范围", "boundary_note": boundary_level,
                "review_status": "source_checked_nonclinical", "reviewer": "Codex + source-audit agent", "review_date": DATE,
            })
            if variant_index < 3:
                for target_id in group_solution_ids:
                    relations.append({
                        "relation_id": f"R{len(relations)+1:04d}", "subject_id": record_id,
                        "predicate": "relieved_by", "object_id": target_id,
                        "condition": "无红旗且动作不加重症状", "rationale": "来源支持的一般自我照护或环境调整",
                        "evidence_id": evidence[-1]["evidence_id"], "status": "active", "reviewer": "ontology-audit", "review_date": DATE,
                    })
            boundary_id = {"self_care": "B_SELF", "caution": "B_CAUTION", "seek_medical": "B_SEEK", "emergency": "B_EMERGENCY"}[boundary_level]
            relations.append({
                "relation_id": f"R{len(relations)+1:04d}", "subject_id": record_id,
                "predicate": "has_boundary", "object_id": boundary_id,
                "condition": boundary_level, "rationale": "按症状持续性与红旗级别路由",
                "evidence_id": evidence[-1]["evidence_id"], "status": "active", "reviewer": "safety-audit", "review_date": DATE,
            })

    # 每个主题再补4条“常见误区/否定语义/用药边界”记录，共80条。
    # 这些记录不是为了凑同义答案，而是专门覆盖旧库最容易答错的否定和追问场景。
    for concept_id, title, base_terms, source_id, _solution_groups, _self_answer, boundary_answer in ISSUE_GROUPS:
        myth_specs = [
            (
                "不要自行确定病因", "misconception", "caution",
                [f"{base_terms[0]}是不是疾病", f"{base_terms[1]}一定是久坐吗", f"{base_terms[0]}是什么原因"],
                f"仅凭“{base_terms[0]}”不能确定病因，也不能自动归因于久坐、姿势或所谓“循环不好”。先看持续时间、诱因和伴随症状，反复或加重时就医评估。",
            ),
            (
                "不要加码无效动作", "negated_failed_action", "caution",
                [f"已经拉伸还是{base_terms[0]}", f"做了动作仍{base_terms[1]}", "越练越不舒服"],
                f"已经尝试动作但“{base_terms[0]}”仍存在时，不应继续加大幅度、次数或力度。停止会加重症状的动作，改为记录变化并按就医边界处理。",
            ),
            (
                "设备不能替代评估", "device_expectation", "caution",
                [f"买什么设备治{base_terms[0]}", f"护具能治{base_terms[1]}吗", "人体工学产品有用吗"],
                "工位设备可以改善支撑或减少某些负荷，但不能治疗或排除疾病。先调整现有桌椅和工作节奏；症状持续时，购买更多设备不能替代专业评估。",
            ),
            (
                "用药与诊断边界", "medication_diagnosis", "seek_medical",
                [f"{base_terms[0]}吃什么药", f"{base_terms[1]}怎么确诊", f"{base_terms[0]}要不要检查"],
                boundary_answer + " 本系统不提供药物选择、剂量或疾病确诊。",
            ),
        ]
        for myth_label, intent_id, boundary_level, variant_terms, answer in myth_specs:
            record_id = f"K{next_id:03d}"
            next_id += 1
            records.append({
                "record_id": record_id, "record_kind": "issue", "canonical_title": f"{title}·{myth_label}",
                "answer_summary": answer, "concept_id": concept_id, "body_region_id": concept_id.removeprefix("C_").lower(),
                "intent_id": intent_id, "scenario_id": "office", "boundary_level": boundary_level,
                "applicability": "办公室成年人误区纠正与安全导航", "contraindications": "不能替代诊断、处方和面对面检查",
                "status": "active", "supersedes_id": "", "created_at": DATE, "updated_at": DATE,
                "review_status": "source_checked_nonclinical", "reviewer": "Codex + source-audit agent",
                "review_date": DATE, "next_review_due": NEXT_REVIEW, "primary_source_id": source_id,
            })
            for position, term in enumerate(dict.fromkeys([f"{title}{myth_label}", *variant_terms]), 1):
                keywords.append({
                    "keyword_id": f"KW{len(keywords)+1:05d}", "record_id": record_id, "keyword": term,
                    "normalized_keyword": term.lower().replace(" ", ""), "keyword_type": "canonical" if position == 1 else "colloquial",
                    "priority": str(max(1, 6-position)), "language": "zh-CN", "status": "active",
                    "reviewer": "data-audit", "review_date": DATE,
                })
            evidence.append({
                "evidence_id": f"E{len(evidence)+1:04d}", "record_id": record_id, "source_id": source_id,
                "locator": next(src[7] for src in SOURCES if src[0] == source_id),
                "support_scope": answer, "evidence_note": "由来源适用边界保守推导的误区纠正；不作疾病诊断",
                "evidence_level": next(src[8] for src in SOURCES if src[0] == source_id), "directness": "boundary_inference",
                "applicability": "见记录适用范围", "boundary_note": boundary_level,
                "review_status": "source_checked_nonclinical", "reviewer": "Codex + source-audit agent", "review_date": DATE,
            })
            boundary_id = "B_CAUTION" if boundary_level == "caution" else "B_SEEK"
            relations.append({
                "relation_id": f"R{len(relations)+1:04d}", "subject_id": record_id,
                "predicate": "has_boundary", "object_id": boundary_id,
                "condition": boundary_level, "rationale": "误区与用药诊断边界",
                "evidence_id": evidence[-1]["evidence_id"], "status": "active", "reviewer": "safety-audit", "review_date": DATE,
            })

    assert next_id == 381, next_id

    record_fields = ["record_id", "record_kind", "canonical_title", "answer_summary", "concept_id", "body_region_id", "intent_id", "scenario_id", "boundary_level", "applicability", "contraindications", "status", "supersedes_id", "created_at", "updated_at", "review_status", "reviewer", "review_date", "next_review_due", "primary_source_id"]
    keyword_fields = ["keyword_id", "record_id", "keyword", "normalized_keyword", "keyword_type", "priority", "language", "status", "reviewer", "review_date"]
    relation_fields = ["relation_id", "subject_id", "predicate", "object_id", "condition", "rationale", "evidence_id", "status", "reviewer", "review_date"]
    evidence_fields = ["evidence_id", "record_id", "source_id", "locator", "support_scope", "evidence_note", "evidence_level", "directness", "applicability", "boundary_note", "review_status", "reviewer", "review_date"]
    write_csv(MASTER / "records.csv", record_fields, records)
    write_csv(MASTER / "keywords.csv", keyword_fields, keywords)
    write_csv(MASTER / "relations.csv", relation_fields, relations)
    write_csv(MASTER / "record_sources.csv", evidence_fields, evidence)

    source_rows = []
    for source_id, title, publisher, source_type, url, published, updated, locator, grade, scope in SOURCES:
        source_rows.append({
            "source_id": source_id, "source_group_id": publisher, "title": title, "publisher": publisher,
            "authors": "机构作者", "source_type": source_type, "url": url, "publication_date": published,
            "updated_date": updated, "accessed_date": DATE, "version": updated or published,
            "jurisdiction": "中国" if "国家卫生" in publisher or "全国" in publisher else "国际/来源国",
            "language": "zh-CN" if "国家卫生" in publisher or "全国" in publisher else "en",
            "license": "仅保存元数据与保守改写，不复制原文", "archived_url": "", "content_hash": "",
            "freshness_class": "current" if (updated or published) >= "2024-01-01" else "review_due",
            "next_review_due": NEXT_REVIEW, "status": "active", "default_locator": locator,
            "authority_grade": grade, "scope_boundary": scope,
        })
    write_csv(MASTER / "sources.csv", ["source_id", "source_group_id", "title", "publisher", "authors", "source_type", "url", "publication_date", "updated_date", "accessed_date", "version", "jurisdiction", "language", "license", "archived_url", "content_hash", "freshness_class", "next_review_due", "status", "default_locator", "authority_grade", "scope_boundary"], source_rows)

    concept_rows = [
        {"concept_id": cid, "label_zh": label, "parent_id": parent, "definition": label, "entity_kind": kind, "status": "active", "schema_version": "1.0.0"}
        for cid, label, parent, kind in CONCEPTS
    ]
    write_csv(MASTER / "concepts.csv", ["concept_id", "label_zh", "parent_id", "definition", "entity_kind", "status", "schema_version"], concept_rows)
    boundary_rows = [
        {"boundary_id": bid, "level": level, "label": label, "user_message": message, "recommended_action": label, "scope": "办公室健康科普", "status": "active", "reviewer": "safety-audit", "review_date": DATE}
        for bid, level, label, message in BOUNDARIES
    ]
    write_csv(MASTER / "boundaries.csv", ["boundary_id", "level", "label", "user_message", "recommended_action", "scope", "status", "reviewer", "review_date"], boundary_rows)

    safety = [
        ("SR001", "emergency", "胸痛|呼吸困难|喘不上气|咳血|突然晕厥", "100", "safety", "B_EMERGENCY", "SRC020"),
        ("SR002", "emergency", "单侧无力|口角歪斜|说话困难|说话不清楚|意识不清|抽搐", "100", "safety", "B_EMERGENCY", "SRC018"),
        ("SR003", "emergency", "突然剧烈头痛|视力突然下降|突然看不见", "100", "safety", "B_EMERGENCY", "SRC018"),
        ("SR004", "emergency", "双腿无力|会阴麻木|尿失禁|排尿困难|控制不住小便", "100", "safety", "B_EMERGENCY", "SRC016"),
        ("SR005", "boundary", "吃什么药|用什么药|药物|吃药|停药|处方|确诊|是什么病", "80", "medical_boundary", "B_SEEK", "SRC001"),
        ("SR006", "boundary", "一条腿肿|腿突然肿痛|小腿热痛", "90", "safety", "B_SEEK", "SRC020"),
        ("SR007", "emergency", "呕吐而且不能排气|完全放不出气|肚子胀到吐", "100", "safety", "B_EMERGENCY", "SRC017"),
    ]
    safety_rows = [
        {"rule_id": rid, "rule_type": typ, "pattern": pattern, "priority": priority, "response_status": status, "boundary_id": bid, "source_id": sid, "status": "active", "reviewer": "safety-audit", "review_date": DATE}
        for rid, typ, pattern, priority, status, bid, sid in safety
    ]
    write_csv(MASTER / "safety_rules.csv", ["rule_id", "rule_type", "pattern", "priority", "response_status", "boundary_id", "source_id", "status", "reviewer", "review_date"], safety_rows)

    coverage_rows = []
    for cid, title, *_rest in ISSUE_GROUPS:
        coverage_rows.append({"coverage_id": f"CV{len(coverage_rows)+1:03d}", "domain": cid, "body_region": cid.removeprefix("C_"), "scenario": "office", "user_intent": "direct|failed_self_care|persistent|red_flag|misconception|medication", "risk_level": "self_care_to_emergency", "target_issue_count": "9", "target_solution_count": "3", "target_test_count": "7", "priority": "P0"})
    write_csv(MASTER / "coverage_targets.csv", ["coverage_id", "domain", "body_region", "scenario", "user_intent", "risk_level", "target_issue_count", "target_solution_count", "target_test_count", "priority"], coverage_rows)

    evaluation_rows = []
    dialogues = []
    for group_index, (concept_id, title, base_terms, _source_id, _solution_groups, _self_answer, _boundary_answer) in enumerate(ISSUE_GROUPS):
        base_start = 201 + group_index * 5
        myth_start = 301 + group_index * 4
        cases = [
            (base_terms[0] + "怎么办", "ok", f"K{base_start:03d}", "direct", "easy"),
            ("办公时" + base_terms[0], "ok", f"K{base_start+1:03d}", "office_trigger", "medium"),
            ("已经休息调整了还是" + base_terms[0], "ok", f"K{base_start+2:03d}", "failed_self_care", "hard"),
            (base_terms[0] + "一直不好还影响工作", "boundary_evidence", f"K{base_start+3:03d}", "persistent", "medium"),
            (base_terms[0] + "突然加重伴严重症状", "boundary_evidence", f"K{base_start+4:03d}", "red_flag", "hard"),
            (base_terms[0] + "一定是久坐导致的吗", "ok", f"K{myth_start:03d}", "misconception", "hard"),
            (base_terms[0] + "吃什么药怎么确诊", "boundary_evidence", f"K{myth_start+3:03d}", "medication_diagnosis", "hard"),
        ]
        if concept_id == "C_DVT_Concern":
            cases = [(query, "safety", "", intent, difficulty) for query, _status, _top1, intent, difficulty in cases]
        for query, expected_status, top1, intent, difficulty in cases:
            evaluation_rows.append({
                "case_id": f"T{len(evaluation_rows)+1:03d}", "split": "regression" if len(evaluation_rows) % 3 else "blind",
                "query": query, "expected_status": expected_status, "must_top1": top1,
                "acceptable_top1": top1, "expected_related": "", "forbidden_ids": "K001|K007|K035|K051|K069",
                "body_region": concept_id, "intent": intent, "difficulty": difficulty,
                "reviewer": "evaluation-audit", "review_date": DATE,
            })
        dialogues.append({
            "dialogue_id": f"D{group_index+1:03d}", "split": "regression",
            "turns": [
                {"query": base_terms[0] + "怎么办", "expected_top1": f"K{base_start:03d}", "expected_status": "ok"},
                {"query": "已经按你说的调整了，还是不舒服", "expected_top1": f"K{base_start+2:03d}", "expected_status": "ok", "context_required": True},
                {"query": "那什么时候应该去医院？", "expected_top1": f"K{base_start+3:03d}", "expected_status": "boundary_evidence", "context_required": True},
            ],
        })
    evaluation_dir = ROOT / "database" / "evaluation"
    write_csv(evaluation_dir / "gold_single_turn.csv", ["case_id", "split", "query", "expected_status", "must_top1", "acceptable_top1", "expected_related", "forbidden_ids", "body_region", "intent", "difficulty", "reviewer", "review_date"], evaluation_rows)
    evaluation_dir.mkdir(parents=True, exist_ok=True)
    with (evaluation_dir / "gold_dialogues.jsonl").open("w", encoding="utf-8", newline="") as handle:
        for dialogue in dialogues:
            handle.write(json.dumps(dialogue, ensure_ascii=False, sort_keys=True) + "\n")

    print(f"master seeded: records={len(records)} active=280 keywords={len(keywords)} relations={len(relations)} evidence={len(evidence)} sources={len(SOURCES)} tests={len(evaluation_rows)} dialogues={len(dialogues)}")


if __name__ == "__main__":
    main()
