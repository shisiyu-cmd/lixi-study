"""Idempotent demo workspace seed so both Teacher Web & Parent H5 showcase live analytics immediately."""

from datetime import date, timedelta
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models.entities import (
    Classroom,
    Exam,
    ExamSubmission,
    KnowledgeNode,
    QuestionKnowledgeLink,
    QuestionRecord,
    Student,
    StudentParentLink,
    Tenant,
    TenantMembership,
    User,
)
from app.services.diagnosis.engine import recompute_student_mastery


def seed_demo_workspace(db: Session) -> None:
    if db.query(User).filter(User.phone_or_email == "teacher@demo.com").first():
        return

    teacher = User(
        phone_or_email="teacher@demo.com",
        full_name="张明远老师",
        hashed_password=hash_password("123456"),
        default_portal="teacher",
    )
    parent = User(
        phone_or_email="parent@demo.com",
        full_name="林妈妈",
        hashed_password=hash_password("123456"),
        default_portal="parent",
    )
    db.add_all([teacher, parent])
    db.flush()

    tenant = Tenant(
        name="理析理科教学中心（演示空间）",
        tenant_type="school",
    )
    db.add(tenant)
    db.flush()

    db.add_all(
        [
            TenantMembership(tenant_id=tenant.id, user_id=teacher.id, role="owner"),
            TenantMembership(tenant_id=tenant.id, user_id=parent.id, role="parent"),
        ]
    )

    cls_senior = Classroom(
        tenant_id=tenant.id,
        name="高二(3)班 · 物理/数学整班",
        stage="senior",
        grade_label="高二",
        mode="school_class",
    )
    cls_tutor = Classroom(
        tenant_id=tenant.id,
        name="初三理科 1对1 辅导组",
        stage="junior",
        grade_label="初三",
        mode="tutor_group",
    )
    db.add_all([cls_senior, cls_tutor])
    db.flush()

    s1 = Student(
        tenant_id=tenant.id,
        classroom_id=cls_senior.id,
        name="林思远",
        student_no="20260301",
        stage="senior",
        grade_label="高二",
        bind_code="DEMO01",
        notes="重点关注高中物理电磁复合场与数学导数分类讨论",
    )
    s2 = Student(
        tenant_id=tenant.id,
        classroom_id=cls_senior.id,
        name="陈语桐",
        student_no="20260302",
        stage="senior",
        grade_label="高二",
        bind_code="DEMO02",
        notes="解析几何计算速度偏慢，化学平衡模块需巩固",
    )
    s3 = Student(
        tenant_id=tenant.id,
        classroom_id=cls_senior.id,
        name="周明哲",
        student_no="20260303",
        stage="senior",
        grade_label="高二",
        bind_code="DEMO03",
        notes="生物遗传概率计算易错",
    )
    s4 = Student(
        tenant_id=tenant.id,
        classroom_id=cls_tutor.id,
        name="赵子涵",
        student_no="J202601",
        stage="junior",
        grade_label="初三",
        bind_code="DEMO04",
        notes="1对1家教学生，初中物理动态电路与浮力综合需加强",
    )
    db.add_all([s1, s2, s3, s4])
    db.flush()

    db.add(
        StudentParentLink(
            student_id=s1.id,
            parent_user_id=parent.id,
            relation_label="母亲",
        )
    )

    nodes_by_code = {n.code: n for n in db.query(KnowledgeNode).all()}

    def _add_submission(
        student: Student,
        title: str,
        subject: str,
        days_ago: int,
        uploader_role: str,
        status: str,
        ai_summary: str,
        q_defs: list[tuple[str, str, str, str, float, float, str | None, str, float, list[str]]],
    ):
        exam = Exam(
            tenant_id=tenant.id,
            classroom_id=student.classroom_id,
            title=title,
            stage=student.stage,
            subject=subject,
            source_mode="free_photo",
            exam_date=date.today() - timedelta(days=days_ago),
            total_score=sum(q[4] for q in q_defs),
            created_by=teacher.id if uploader_role == "teacher" else parent.id,
        )
        db.add(exam)
        db.flush()

        total_obt = sum(q[5] for q in q_defs)
        total_max = sum(q[4] for q in q_defs)
        sub = ExamSubmission(
            tenant_id=tenant.id,
            exam_id=exam.id,
            student_id=student.id,
            uploaded_by=teacher.id if uploader_role == "teacher" else parent.id,
            uploader_role=uploader_role,
            status=status,
            raw_images=[],
            total_obtained=total_obt,
            total_max=total_max,
            ai_summary=ai_summary,
            parser_provider="seed-demo",
        )
        db.add(sub)
        db.flush()

        for idx, (qno, qtype, stem, ans, max_s, obt_s, err, analysis, conf, codes) in enumerate(q_defs, start=1):
            qr = QuestionRecord(
                submission_id=sub.id,
                order_index=idx,
                question_no=qno,
                question_type=qtype,
                stem_latex=stem,
                student_answer_summary=ans,
                max_score=max_s,
                obtained_score=obt_s,
                is_correct=obt_s >= max_s * 0.99,
                error_type=err,
                ai_analysis=analysis,
                confidence=conf,
                teacher_verified=(status == "confirmed"),
            )
            db.add(qr)
            db.flush()
            for code in codes:
                node = nodes_by_code.get(code)
                if node:
                    db.add(QuestionKnowledgeLink(question_record_id=qr.id, knowledge_node_id=node.id, weight=1.0))

    # --- 林思远 (高二): 物理 2 次考试 + 数学 1 次 + 化学 1 次 + 生物 1 次 ---
    _add_submission(
        s1,
        "高二上期中物理测验",
        "physics",
        24,
        "teacher",
        "confirmed",
        "受力分析与圆周运动临界条件失分集中，牛顿第二定律板块模型思路尚不稳固。",
        [
            ("1", "choice", "质点做匀变速直线运动的 $v-t$ 图像位移计算", "答案正确", 4, 4, None, "图像面积法掌握扎实。", 0.96, ["SP-01"]),
            ("5", "choice", "斜面上物体在水平外力变化过程中的静摩擦力突变分析", "漏掉摩擦力反向阶段", 4, 0, "受力/电路图分析遗漏", "正交分解需判断临界零摩擦力位置。", 0.91, ["SP-02"]),
            ("9", "calculation", "木板-滑块相对滑动的牛顿第二定律分段加速计算", "共速后静摩擦力判断失误，得 5/10 分", 10, 5, "临界与多过程分析不清", "未验证共速后整体加速度是否超过最大静摩擦加速度。", 0.89, ["SP-03"]),
            ("12", "calculation", "竖直平面轻绳/轻杆圆周运动最高点临界速度求法", "套用错临界条件 $v=\\sqrt{gR}$，得 4/10 分", 10, 4, "物理模型构建错误", "轻杆模型最高点最小速度可为 0，与轻绳模型混淆。", 0.92, ["SP-05"]),
            ("14", "calculation", "带电粒子在静电场中的类平抛偏转位移与偏转角", "计算准确，得 10/12 分", 12, 10, "计算失误", "末速度合成时根号化简小误。", 0.90, ["SP-09"]),
        ],
    )
    _add_submission(
        s1,
        "高二电磁学单元周测（家长拍照上传）",
        "physics",
        3,
        "parent",
        "review_needed",
        "电磁复合场与磁场圆周轨迹失分严重，根源与前置圆周运动及牛顿定律模型薄弱高度相关。",
        [
            ("3", "choice", "带电粒子垂直进入匀强磁场做匀速圆周运动的周期与半径比较", "正确套用 $R=\\frac{mv}{qB}$，选对", 4, 4, None, "基础半径公式熟练。", 0.94, ["SP-11"]),
            ("8", "experiment", "伏安法测电源电动势 $E$ 和内阻 $r$ 的系统误差分析", "把外接法测得 $E_{测}$ 错判为偏大", 8, 4, "实验原理与误差分析薄弱", "电压表分流等效电源内阻并联，应导致 $E_{测}<E_{真}$。", 0.72, ["SP-10"]),
            ("13", "calculation", "带电粒子先后经过正交电磁场与有界匀强磁场的轨迹与落点坐标", "未准确画出几何圆心，得 5/14 分", 14, 5, "临界与多过程分析不清", "几何定圆心与相切临界半径求解薄弱，建议同步补强圆周运动模型。", 0.75, ["SP-12", "SP-11"]),
            ("15", "calculation", "双金属棒在匀强磁场光滑导轨上运动的电磁感应动量综合", "安培力冲量列式正确，能量守恒漏算焦耳热，得 7/14 分", 14, 7, "物理模型构建错误", "双杆最终共速条件理解正确，但系统动能减少量全部转化为总焦耳热未完整列出。", 0.88, ["SP-13", "SP-08"]),
        ],
    )
    _add_submission(
        s1,
        "高二数学导数与圆锥曲线月考",
        "math",
        6,
        "teacher",
        "confirmed",
        "预备知识与立体几何表现优秀，含参导数分类讨论与圆锥曲线联立计算是主要拉分项。",
        [
            ("1", "choice", "集合 $A=\\{x\\mid x^2-4x+3\\le 0\\}$ 与充分必要条件判断", "正确", 5, 5, None, "基础稳固。", 0.97, ["SM-01"]),
            ("6", "choice", "基本不等式求 $\\frac{1}{a}+\\frac{4}{b}$ 最小值", "取等条件漏验证，选错", 5, 0, "逻辑推导断层", "基本不等式使用需严守“一正二定三相等”。", 0.91, ["SM-02"]),
            ("11", "choice", "利用导数研究 $f(x)=xe^x - ax$ 单调区间", "求导准确，极值点判断正确", 5, 5, None, "常规导数单调性掌握良好。", 0.93, ["SM-05"]),
            ("18", "calculation", "空间向量法求四棱锥二面角正弦值", "建系与法向量计算全部正确，得 12/12 分", 12, 12, None, "立体几何空间向量优势明显。", 0.95, ["SM-13"]),
            ("20", "calculation", "含参函数 $f(x)=\\ln x - ax + 1 \\le 0$ 恒成立求参数范围", "漏讨论 $a\\le 0$ 情形，得 5/12 分", 12, 5, "数形结合与分类讨论不足", "含参导数必须先划分参数使导数无零点的区间。", 0.88, ["SM-06", "SM-05"]),
            ("21", "calculation", "过抛物线焦点直线与曲线联立证明定值问题", "韦达定理展开时符号算错，得 6/12 分", 12, 6, "计算失误", "解析几何联立思路清晰，但中段代数化简出错率偏高。", 0.86, ["SM-16"]),
        ],
    )
    _add_submission(
        s1,
        "高二化学反应原理阶段测",
        "chemistry",
        9,
        "teacher",
        "confirmed",
        "离子方程式基础扎实，水溶液三大守恒与原电池离子交换膜书写薄弱。",
        [
            ("2", "choice", "常见离子共存与离子方程式拆写正误判断", "正确", 4, 4, None, "离子反应基础良好。", 0.95, ["SC-02"]),
            ("7", "choice", "氧化还原反应得失电子守恒求未知化合价", "配平电子转移数算错", 4, 0, "化学计量与守恒计算失误", "双线桥标明变价原子个数再配平。", 0.89, ["SC-03"]),
            ("14", "calculation", "醋酸与氢氧化钠混合溶液的电荷守恒与物料守恒比较", "物料守恒系数漏写 2，得 4/10 分", 10, 4, "反应原理与平衡移动混淆", "三大守恒需从溶液初始溶质比例推导物料守恒。", 0.87, ["SC-07"]),
            ("16", "experiment", "新型锂硫二次电池充放电电极反应式与质子交换膜迁移方向", "正负极判断正确，充电阳极反应写反，得 6/12 分", 12, 6, "化学用语与方程式书写错误", "充电时阳极与放电正极互为逆反应，需同步配平电解质介质。", 0.85, ["SC-08"]),
        ],
    )
    _add_submission(
        s1,
        "高二生物遗传与稳态周练",
        "biology",
        5,
        "parent",
        "confirmed",
        "细胞结构与稳态概念清晰，光合呼吸曲线辨析和系谱图概率计算是失分重灾区。",
        [
            ("1", "choice", "细胞器结构功能与分泌蛋白合成运输途径", "全对", 4, 4, None, "细胞基础扎实。", 0.96, ["SB-01"]),
            ("6", "choice", "光照强度对净光合速率影响的 $CO_2$ 曲线分析", "混淆净光合与总光合，错选", 4, 0, "图表与坐标曲线信息误读", "明确纵坐标为净吸收速率，总光合=净光合+呼吸。", 0.90, ["SB-03"]),
            ("15", "calculation", "两对等位基因自由组合 $9:3:3:1$ 变式（$9:6:1$）推算子代基因型比例", "未先拆分成两对分离定律，得 5/10 分", 10, 5, "遗传规律与概率计算失误", "将双显、单显、双隐归类后再用乘法原理计算更稳妥。", 0.88, ["SB-05"]),
            ("17", "calculation", "伴 X 隐性遗传系谱图推导携带者概率", "把正常个体中杂合子比例错算为 1/2，得 5/12 分", 12, 5, "遗传规律与概率计算失误", "常染色体隐性正常表型中 $Aa$ 为 $2/3$，需注意先判遗传方式再算条件概率。", 0.89, ["SB-06"]),
        ],
    )

    # --- 陈语桐 & 周明哲 (高二整班对照数据，让老师端班级共性薄弱点一目了然) ---
    _add_submission(
        s2,
        "高二电磁学单元周测",
        "physics",
        3,
        "teacher",
        "confirmed",
        "基础受力与电场良好，复合场几何轨迹与实验误差是共性薄弱点。",
        [
            ("3", "choice", "磁场圆周半径公式应用", "正确", 4, 4, None, "掌握良好。", 0.95, ["SP-11"]),
            ("8", "experiment", "测电源电动势与内阻误差分析", "误差方向判反", 8, 3, "实验原理与误差分析薄弱", "等效电源法需强化。", 0.90, ["SP-10"]),
            ("13", "calculation", "电磁复合场轨迹求解", "几何圆心定位偏差，得 6/14 分", 14, 6, "临界与多过程分析不清", "建议加强磁场圆心作图规范。", 0.91, ["SP-12"]),
        ],
    )
    _add_submission(
        s2,
        "高二数学导数与圆锥曲线月考",
        "math",
        6,
        "teacher",
        "confirmed",
        "函数性质良好，圆锥曲线联立运算超时丢分。",
        [
            ("11", "choice", "导数单调性判断", "正确", 5, 5, None, "掌握扎实。", 0.94, ["SM-05"]),
            ("20", "calculation", "含参导数恒成立", "得 7/12 分", 12, 7, "数形结合与分类讨论不足", "端点效应与分类讨论边界需补全。", 0.89, ["SM-06"]),
            ("21", "calculation", "椭圆联立定点证明", "只完成联立，未算出定值，得 4/12 分", 12, 4, "计算失误", "提升韦达代入化简熟练度。", 0.90, ["SM-16"]),
        ],
    )
    _add_submission(
        s3,
        "高二电磁学单元周测",
        "physics",
        3,
        "teacher",
        "confirmed",
        "牛顿定律与复合场均有明显失分。",
        [
            ("9", "calculation", "牛顿定律板块连接体", "得 4/10 分", 10, 4, "物理模型构建错误", "隔离法与整体法切换不熟。", 0.90, ["SP-03"]),
            ("13", "calculation", "电磁复合场组合运动", "得 4/14 分", 14, 4, "临界与多过程分析不清", "先补牛顿定律与圆周运动基础。", 0.88, ["SP-12"]),
        ],
    )

    # --- 赵子涵 (初三 1对1家教学生) ---
    _add_submission(
        s4,
        "初三物理一模模拟卷",
        "physics",
        4,
        "teacher",
        "confirmed",
        "声光热和基础力学表现不错，浮力综合与滑动变阻器动态电路失分集中。",
        [
            ("2", "choice", "凸透镜成像规律应用", "正确", 3, 3, None, "口诀与光路图掌握扎实。", 0.96, ["JP-01"]),
            ("9", "choice", "液体压强与容器底部压力比较", "混淆柱形与非柱形容器压力，选错", 3, 0, "物理模型构建错误", "先算 $p=\\rho g h$ 再用 $F=pS$，勿直接等于液重。", 0.92, ["JP-05"]),
            ("14", "calculation", "阿基米德原理与浮沉条件求实心物体密度", "未判断物体最终漂浮还是沉底，得 4/10 分", 10, 4, "临界与多过程分析不清", "先算完全浸没时的最大浮力与重力比较确定状态。", 0.90, ["JP-06"]),
            ("18", "calculation", "串联滑动变阻器动态电路电表安全范围计算", "漏算电流表量程限制，得 5/10 分", 10, 5, "受力/电路图分析遗漏", "动态电路范围题必须同时核对电流表、电压表和变阻器三大安全上限。", 0.87, ["JP-10", "JP-09"]),
        ],
    )
    _add_submission(
        s4,
        "初三数学二次函数与圆专题测",
        "math",
        2,
        "parent",
        "review_needed",
        "方程运算扎实，二次函数几何压轴与圆切线辅助线构造需重点突破。",
        [
            ("3", "choice", "一元二次方程根的判别式求参数范围", "正确", 4, 4, None, "韦达与判别式熟练。", 0.95, ["JM-05"]),
            ("10", "calculation", "圆的切线判定定理与相似三角形求半径", "忘连圆心与切点构造直角，得 4/10 分", 10, 4, "数形结合与分类讨论不足", "“见切点连半径得垂直”是圆几何第一辅助线法则。", 0.74, ["JM-15", "JM-14"]),
            ("12", "calculation", "二次函数与等腰三角形存在性分类讨论", "只讨论一种顶点情况，得 5/12 分", 12, 5, "数形结合与分类讨论不足", "等腰三角形存在性必须按三边两两相等画两圆一中垂线分类。", 0.88, ["JM-10", "JM-09"]),
        ],
    )

    db.commit()

    # Pre-compute snapshots for all demo students
    for st in [s1, s2, s3, s4]:
        for subj in ["math", "physics", "chemistry", "biology"]:
            recompute_student_mastery(db, st, subj)
