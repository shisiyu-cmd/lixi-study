"""
自有商用合规的初高中数理化生课标知识图谱种子数据
依据中国义务教育课程标准（2022年版）及普通高中课程标准构建。
包含 2学段(初中/高中) × 4学科(数学/物理/化学/生物) 的核心知识节点、大模块分组与先修依赖边(DAG)。
"""

from sqlalchemy.orm import Session
from app.models.entities import KnowledgeEdge, KnowledgeNode
from app.seeds.pep_2025_expansion import PEP_2025_EDGES, PEP_2025_NODES

SUBJECT_LABELS = {
    "math": "数学",
    "physics": "物理",
    "chemistry": "化学",
    "biology": "生物",
}

STAGE_LABELS = {
    "junior": "初中",
    "senior": "高中",
}

SUBJECT_ERROR_TYPES: dict[str, list[str]] = {
    "math": [
        "概念理解偏差",
        "公式定理遗忘",
        "逻辑推导断层",
        "计算失误",
        "数形结合与分类讨论不足",
        "审题条件遗漏",
    ],
    "physics": [
        "物理模型构建错误",
        "公式选取与单位误用",
        "临界与多过程分析不清",
        "受力/电路图分析遗漏",
        "图像与数据信息误读",
        "实验原理与误差分析薄弱",
    ],
    "chemistry": [
        "化学用语与方程式书写错误",
        "物质性质与转化推断受阻",
        "化学计量与守恒计算失误",
        "反应原理与平衡移动混淆",
        "有机结构与同分异构遗漏",
        "实验操作与除杂方案缺陷",
    ],
    "biology": [
        "核心概念辨析不清",
        "代谢与稳态调节链路断裂",
        "遗传规律与概率计算失误",
        "图表与坐标曲线信息误读",
        "实验变量与对照设计薄弱",
        "专业术语表述不规范",
    ],
}

# Tuple format: (code, stage, subject, module, chapter, name, difficulty)
KNOWLEDGE_NODES_SEED: list[tuple[str, str, str, str, str, str, int]] = [
    # ==================== 初中数学 (junior / math) ====================
    ("JM-01", "junior", "math", "数与式", "有理数与实数", "有理数与实数混合运算", 2),
    ("JM-02", "junior", "math", "数与式", "整式与因式分解", "整式乘除与因式分解", 3),
    ("JM-03", "junior", "math", "数与式", "分式与二次根式", "分式化简求值与二次根式", 3),
    ("JM-04", "junior", "math", "方程与不等式", "一次方程与不等式", "一元一次方程与不等式组", 2),
    ("JM-05", "junior", "math", "方程与不等式", "一元二次方程", "一元二次方程解法与韦达定理", 3),
    ("JM-06", "junior", "math", "方程与不等式", "方程应用", "分式方程与列方程解应用题", 4),
    ("JM-07", "junior", "math", "函数", "一次函数", "一次函数图像、性质与实际应用", 3),
    ("JM-08", "junior", "math", "函数", "反比例函数", "反比例函数图像与k的几何意义", 4),
    ("JM-09", "junior", "math", "函数", "二次函数", "二次函数图像性质与最值问题", 4),
    ("JM-10", "junior", "math", "函数", "二次函数综合", "二次函数与几何图形综合压轴", 5),
    ("JM-11", "junior", "math", "平面几何", "三角形", "全等三角形判定与辅助线构造", 4),
    ("JM-12", "junior", "math", "平面几何", "勾股定理", "勾股定理与特殊直角三角形", 3),
    ("JM-13", "junior", "math", "平面几何", "四边形", "平行四边形与特殊四边形证明", 4),
    ("JM-14", "junior", "math", "平面几何", "相似与三角函数", "相似三角形判定与锐角三角函数", 4),
    ("JM-15", "junior", "math", "平面几何", "圆", "圆周角、切线证明与弧长扇形面积", 5),
    ("JM-16", "junior", "math", "统计与概率", "统计与概率", "统计量分析与列表/树状图求概率", 2),

    # ==================== 高中数学 (senior / math) ====================
    ("SM-01", "senior", "math", "预备知识", "集合与常用逻辑", "集合运算与充分必要条件", 2),
    ("SM-02", "senior", "math", "预备知识", "不等式", "一元二次不等式与基本不等式最值", 3),
    ("SM-03", "senior", "math", "函数与导数", "函数性质", "函数单调性、奇偶性与对称性", 4),
    ("SM-04", "senior", "math", "函数与导数", "指对幂函数", "指数、对数函数比较大小与图像", 3),
    ("SM-05", "senior", "math", "函数与导数", "导数基础", "导数几何意义与单调性极值", 4),
    ("SM-06", "senior", "math", "函数与导数", "导数综合", "含参导数分类讨论与零点/恒成立证明", 5),
    ("SM-07", "senior", "math", "三角与向量", "三角恒等变换", "三角函数图像性质与恒等变换", 3),
    ("SM-08", "senior", "math", "三角与向量", "解三角形", "正余弦定理与三角形最值范围", 4),
    ("SM-09", "senior", "math", "三角与向量", "平面向量", "平面向量数量积、共线与坐标运算", 3),
    ("SM-10", "senior", "math", "数列", "等差等比数列", "等差与等比数列通项及前n项和", 3),
    ("SM-11", "senior", "math", "数列", "数列综合", "递推求通项与错位相减/裂项求和", 4),
    ("SM-12", "senior", "math", "立体几何", "空间位置关系", "空间线面平行与垂直判定证明", 3),
    ("SM-13", "senior", "math", "立体几何", "空间向量", "空间向量求线面角、二面角与距离", 4),
    ("SM-14", "senior", "math", "解析几何", "直线与圆", "直线方程与圆的位置关系", 3),
    ("SM-15", "senior", "math", "解析几何", "圆锥曲线基础", "椭圆、双曲线与抛物线定义及离心率", 4),
    ("SM-16", "senior", "math", "解析几何", "圆锥曲线综合", "直线与圆锥曲线联立、韦达与定点定值", 5),
    ("SM-17", "senior", "math", "概率与统计", "概率分布", "排列组合、条件概率与随机变量分布列", 4),
    ("SM-18", "senior", "math", "概率与统计", "统计回归", "抽样统计、线性回归与独立性检验", 3),

    # ==================== 初中物理 (junior / physics) ====================
    ("JP-01", "junior", "physics", "声光热", "光学", "光的反射、折射与凸透镜成像规律", 3),
    ("JP-02", "junior", "physics", "声光热", "热学", "物态变化、比热容与热值计算", 3),
    ("JP-03", "junior", "physics", "力学基础", "运动与力", "速度计算、二力平衡与摩擦力分析", 3),
    ("JP-04", "junior", "physics", "力学基础", "质量与密度", "密度测量实验与固体液体密度计算", 3),
    ("JP-05", "junior", "physics", "压强与浮力", "压强", "固体压强、液体压强与大气压强", 4),
    ("JP-06", "junior", "physics", "压强与浮力", "浮力", "阿基米德原理与物体浮沉条件综合", 5),
    ("JP-07", "junior", "physics", "功与机械", "简单机械", "杠杆平衡条件与滑轮组机械效率", 4),
    ("JP-08", "junior", "physics", "功与机械", "功和机械能", "功、功率计算与机械能转化", 3),
    ("JP-09", "junior", "physics", "电学", "电路与欧姆定律", "串并联电路识别、故障分析与欧姆定律", 4),
    ("JP-10", "junior", "physics", "电学", "动态电路", "滑动变阻器动态电路分析与范围计算", 5),
    ("JP-11", "junior", "physics", "电学", "电功与电功率", "电功率综合计算与焦耳定律", 5),
    ("JP-12", "junior", "physics", "电与磁", "电生磁与磁生电", "电磁铁、电动机与电磁感应原理", 3),

    # ==================== 高中物理 (senior / physics) ====================
    ("SP-01", "senior", "physics", "运动与力", "匀变速直线运动", "匀变速直线运动规律与v-t图像分析", 3),
    ("SP-02", "senior", "physics", "运动与力", "相互作用", "受力分析、正交分解与动态平衡", 3),
    ("SP-03", "senior", "physics", "运动与力", "牛顿运动定律", "牛顿第二定律、连接体与板块/传送带模型", 5),
    ("SP-04", "senior", "physics", "曲线与天体", "抛体运动", "运动的合成与分解及平抛运动规律", 3),
    ("SP-05", "senior", "physics", "曲线与天体", "圆周运动", "向心力来源分析与竖直面圆周临界问题", 4),
    ("SP-06", "senior", "physics", "曲线与天体", "万有引力", "天体运动、卫星变轨与宇宙速度", 4),
    ("SP-07", "senior", "physics", "能量与动量", "功和动能定理", "变力做功、动能定理与机械能守恒", 4),
    ("SP-08", "senior", "physics", "能量与动量", "动量守恒", "动量定理、碰撞模型与动量能量综合", 5),
    ("SP-09", "senior", "physics", "电磁学", "静电场", "库仑定律、电场强度、电势能与带电粒子偏转", 4),
    ("SP-10", "senior", "physics", "电磁学", "恒定电流与实验", "闭合电路欧姆定律与电学实验电路/误差分析", 4),
    ("SP-11", "senior", "physics", "电磁学", "磁场", "安培力、洛伦兹力与带电粒子在磁场中的圆周运动", 5),
    ("SP-12", "senior", "physics", "电磁学", "复合场", "带电粒子在电磁复合场/组合场中的运动", 5),
    ("SP-13", "senior", "physics", "电磁学", "电磁感应", "法拉第电磁感应定律、楞次定律与双杆/导轨模型", 5),
    ("SP-14", "senior", "physics", "电磁学", "交变电流", "正弦交变电流有效值与理想变压器动态分析", 3),
    ("SP-15", "senior", "physics", "热光原", "热学与光学原子", "理想气体状态方程、光的折射全反射与光电效应", 3),

    # ==================== 初中化学 (junior / chemistry) ====================
    ("JC-01", "junior", "chemistry", "物质构成", "微观粒子与化学用语", "原子结构、化合价与化学式书写", 2),
    ("JC-02", "junior", "chemistry", "化学变化", "质量守恒与方程式", "质量守恒定律与化学方程式配平", 3),
    ("JC-03", "junior", "chemistry", "常见物质", "空气氧气与碳", "氧气与二氧化碳实验室制取及性质", 3),
    ("JC-04", "junior", "chemistry", "溶液", "水与溶液", "溶解度曲线分析与溶质质量分数计算", 4),
    ("JC-05", "junior", "chemistry", "金属与酸碱盐", "金属活动性", "金属活动性顺序、滤液滤渣成分推断", 4),
    ("JC-06", "junior", "chemistry", "金属与酸碱盐", "酸碱盐性质", "常见酸碱盐性质与复分解反应条件", 4),
    ("JC-07", "junior", "chemistry", "综合推理与实验", "物质推断与除杂", "框图物质推断、离子共存与除杂鉴别", 5),
    ("JC-08", "junior", "chemistry", "综合推理与实验", "化学计算与探究", "结合坐标图像/实验数据的综合化学计算", 5),

    # ==================== 高中化学 (senior / chemistry) ====================
    ("SC-01", "senior", "chemistry", "化学计量与反应", "物质的量", "物质的量、阿伏加德罗常数与溶液配制", 3),
    ("SC-02", "senior", "chemistry", "化学计量与反应", "离子反应", "离子方程式正误判断与离子共存", 3),
    ("SC-03", "senior", "chemistry", "化学计量与反应", "氧化还原", "氧化还原配平、强弱比较与得失电子守恒计算", 4),
    ("SC-04", "senior", "chemistry", "元素化合物", "金属与非金属", "钠铁铝铜及氯硫氮硅元素转化关系", 3),
    ("SC-05", "senior", "chemistry", "物质结构", "元素周期律与结构", "元素周期律推断、化学键与晶体结构", 4),
    ("SC-06", "senior", "chemistry", "化学反应原理", "热化学与速率平衡", "盖斯定律、化学平衡移动与平衡常数K计算", 5),
    ("SC-07", "senior", "chemistry", "化学反应原理", "水溶液离子平衡", "弱电解质电离、盐类水解、沉淀溶解平衡与守恒式", 5),
    ("SC-08", "senior", "chemistry", "化学反应原理", "电化学", "原电池与电解池电极反应式书写及离子交换膜", 5),
    ("SC-09", "senior", "chemistry", "有机化学", "有机推断与合成", "官能团性质、同分异构体数目判断与有机合成路线", 4),
    ("SC-10", "senior", "chemistry", "化学实验与工艺", "工艺流程与实验综合", "无机化工流程分析与定量实验滴定计算", 5),

    # ==================== 初中生物 (junior / biology) ====================
    ("JB-01", "junior", "biology", "细胞与结构", "显微镜与细胞", "显微镜操作与动植物细胞结构比较", 2),
    ("JB-02", "junior", "biology", "植物生理", "三大生理作用", "光合作用、呼吸作用与蒸腾作用综合及曲线分析", 4),
    ("JB-03", "junior", "biology", "人体生理", "消化与呼吸", "食物消化吸收与肺泡/组织气体交换", 3),
    ("JB-04", "junior", "biology", "人体生理", "循环与泌尿", "血液循环路径、心脏结构与尿液形成过程", 4),
    ("JB-05", "junior", "biology", "生命调节", "神经与激素调节", "反射弧结构、激素作用与传染病免疫", 3),
    ("JB-06", "junior", "biology", "遗传与生态", "遗传变异基础", "基因显隐性判断、伴性/常染色体遗传图谱", 4),
    ("JB-07", "junior", "biology", "遗传与生态", "生态系统", "食物链食物网、物质循环与生态平衡", 3),
    ("JB-08", "junior", "biology", "科学探究", "对照实验设计", "单一变量原则与对照实验结果分析", 4),

    # ==================== 高中生物 (senior / biology) ====================
    ("SB-01", "senior", "biology", "细胞基础", "细胞分子与结构", "蛋白质核酸结构、细胞器分工与物质跨膜运输", 3),
    ("SB-02", "senior", "biology", "细胞代谢", "酶与ATP", "酶特性曲线分析与ATP供能机制", 3),
    ("SB-03", "senior", "biology", "细胞代谢", "细胞呼吸与光合", "有氧/无氧呼吸与光合作用过程及净光合曲线综合", 5),
    ("SB-04", "senior", "biology", "细胞分裂", "有丝与减数分裂", "有丝分裂与减数分裂染色体/DNA变化图像辨析", 4),
    ("SB-05", "senior", "biology", "遗传与变异", "孟德尔遗传规律", "分离与自由组合定律、9:3:3:1变式及概率计算", 5),
    ("SB-06", "senior", "biology", "遗传与变异", "伴性遗传与系谱图", "伴性遗传判断、系谱图分析与基因定位实验", 5),
    ("SB-07", "senior", "biology", "遗传与变异", "遗传分子基础", "DNA复制、转录翻译过程与中心法则计算", 4),
    ("SB-08", "senior", "biology", "遗传与变异", "变异与进化", "基因突变、染色体变异、育种与现代生物进化", 4),
    ("SB-09", "senior", "biology", "稳态与调节", "神经-体液-免疫", "兴奋传导传递、血糖/体温/水盐平衡与特异性免疫", 4),
    ("SB-10", "senior", "biology", "稳态与调节", "植物激素调节", "生长素极性运输、两重性与植物激素实验分析", 3),
    ("SB-11", "senior", "biology", "生态与工程", "种群群落生态", "种群增长曲线、群落演替与生态系统能量流动计算", 4),
    ("SB-12", "senior", "biology", "生态与工程", "生物技术与基因工程", "发酵工程、PCR扩增、限制酶切割与基因工程载体", 4),
]

# Prerequisite edges: (prerequisite_code, target_code)
KNOWLEDGE_EDGES_SEED: list[tuple[str, str]] = [
    # 初中数学
    ("JM-01", "JM-02"), ("JM-02", "JM-03"), ("JM-02", "JM-05"), ("JM-04", "JM-05"),
    ("JM-03", "JM-06"), ("JM-05", "JM-06"), ("JM-04", "JM-07"), ("JM-07", "JM-08"),
    ("JM-05", "JM-09"), ("JM-07", "JM-09"), ("JM-09", "JM-10"), ("JM-11", "JM-10"),
    ("JM-11", "JM-13"), ("JM-12", "JM-14"), ("JM-11", "JM-14"), ("JM-14", "JM-15"),
    ("JM-12", "JM-15"),
    # 高中数学
    ("SM-01", "SM-02"), ("SM-02", "SM-03"), ("SM-03", "SM-04"), ("SM-03", "SM-05"),
    ("SM-04", "SM-05"), ("SM-05", "SM-06"), ("SM-02", "SM-06"), ("SM-07", "SM-08"),
    ("SM-09", "SM-08"), ("SM-10", "SM-11"), ("SM-12", "SM-13"), ("SM-09", "SM-13"),
    ("SM-14", "SM-15"), ("SM-15", "SM-16"), ("SM-02", "SM-16"),
    # 初中物理
    ("JP-03", "JP-05"), ("JP-04", "JP-05"), ("JP-05", "JP-06"), ("JP-03", "JP-06"),
    ("JP-03", "JP-07"), ("JP-07", "JP-08"), ("JP-09", "JP-10"), ("JP-09", "JP-11"),
    ("JP-10", "JP-11"), ("JP-09", "JP-12"),
    # 高中物理
    ("SP-01", "SP-03"), ("SP-02", "SP-03"), ("SP-01", "SP-04"), ("SP-03", "SP-04"),
    ("SP-03", "SP-05"), ("SP-04", "SP-05"), ("SP-05", "SP-06"), ("SP-03", "SP-07"),
    ("SP-05", "SP-07"), ("SP-03", "SP-08"), ("SP-07", "SP-08"), ("SP-02", "SP-09"),
    ("SP-07", "SP-09"), ("SP-04", "SP-09"), ("SP-09", "SP-10"), ("SP-05", "SP-11"),
    ("SP-02", "SP-11"), ("SP-09", "SP-12"), ("SP-11", "SP-12"), ("SP-03", "SP-12"),
    ("SP-07", "SP-12"), ("SP-10", "SP-13"), ("SP-11", "SP-13"), ("SP-03", "SP-13"),
    ("SP-07", "SP-13"), ("SP-08", "SP-13"), ("SP-13", "SP-14"),
    # 初中化学
    ("JC-01", "JC-02"), ("JC-02", "JC-03"), ("JC-02", "JC-05"), ("JC-02", "JC-06"),
    ("JC-05", "JC-07"), ("JC-06", "JC-07"), ("JC-03", "JC-07"), ("JC-04", "JC-08"),
    ("JC-02", "JC-08"), ("JC-06", "JC-08"),
    # 高中化学
    ("SC-01", "SC-02"), ("SC-01", "SC-03"), ("SC-02", "SC-04"), ("SC-03", "SC-04"),
    ("SC-04", "SC-05"), ("SC-01", "SC-06"), ("SC-06", "SC-07"), ("SC-02", "SC-07"),
    ("SC-03", "SC-08"), ("SC-02", "SC-08"), ("SC-05", "SC-09"), ("SC-03", "SC-10"),
    ("SC-04", "SC-10"), ("SC-07", "SC-10"),
    # 初中生物
    ("JB-01", "JB-02"), ("JB-03", "JB-04"), ("JB-04", "JB-05"), ("JB-02", "JB-07"),
    ("JB-02", "JB-08"),
    # 高中生物
    ("SB-01", "SB-02"), ("SB-02", "SB-03"), ("SB-01", "SB-03"), ("SB-01", "SB-04"),
    ("SB-04", "SB-05"), ("SB-05", "SB-06"), ("SB-04", "SB-06"), ("SB-01", "SB-07"),
    ("SB-07", "SB-08"), ("SB-04", "SB-08"), ("SB-01", "SB-09"), ("SB-03", "SB-11"),
    ("SB-07", "SB-12"),
]

KNOWLEDGE_NODES_SEED.extend(PEP_2025_NODES)
KNOWLEDGE_EDGES_SEED.extend(PEP_2025_EDGES)


def seed_knowledge_graph(db: Session) -> dict[str, int]:
    """Idempotently populate knowledge nodes and prerequisite edges."""
    existing_nodes = {n.code: n for n in db.query(KnowledgeNode).all()}
    created_nodes = 0
    for code, stage, subject, module, chapter, name, difficulty in KNOWLEDGE_NODES_SEED:
        if code not in existing_nodes:
            node = KnowledgeNode(
                code=code,
                stage=stage,
                subject=subject,
                module=module,
                chapter=chapter,
                name=name,
                difficulty=difficulty,
                curriculum_ref="国家课程标准主干知识点",
            )
            db.add(node)
            db.flush()
            existing_nodes[code] = node
            created_nodes += 1

    existing_edges = {
        (e.source_node_id, e.target_node_id, e.relation_type)
        for e in db.query(KnowledgeEdge).all()
    }
    created_edges = 0
    for src_code, dst_code in KNOWLEDGE_EDGES_SEED:
        src = existing_nodes.get(src_code)
        dst = existing_nodes.get(dst_code)
        if src and dst and (src.id, dst.id, "prerequisite") not in existing_edges:
            db.add(
                KnowledgeEdge(
                    source_node_id=src.id,
                    target_node_id=dst.id,
                    relation_type="prerequisite",
                )
            )
            existing_edges.add((src.id, dst.id, "prerequisite"))
            created_edges += 1

    db.commit()
    return {"nodes_created": created_nodes, "edges_created": created_edges, "total_nodes": len(existing_nodes)}
