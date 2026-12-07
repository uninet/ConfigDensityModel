# -*- coding: utf-8 -*-
"""
官网落分事实库 · line_a（A 线基座）—— 三线参数卡结构化转录
================================================
来源（shared/，2026-11-28~30 检索）：
  A线《官网车系全在售版本参数卡_20万+档12车系与零跑Lafa5_并行搜索员A_20261130.md》
  B线《15-20万档6车系全在售版本统一口径参数卡_并行搜索员B_20261130.md》
  C线《10-15万档全在售版本_统一口径30项参数卡要点清单_搜索员C_20261130.md》

用途：scoring/generator/autofill.py 读取本库，按 docs/model-spec.md v3.4 锚点规则逐版落 30 项分，
生成 scoring/inputs/site-batch-inputs.yaml（30项逐项分+证据级+P0价格+时间戳）→ sitegen.py 消费。
本文件只转录【事实】，不包含分数；分数一律由锚点规则推导，缺证据项按 △ 中性落分。

字段速查：
  volts 电压 | charge_min 30-80%分钟 | integration 电驱集成 | motor_kw/rwd/zero100 动力
  bwh 电池kWh | supplier 电池供应商档(ningde/first/mix/second) | rng CLTC续航
  curb 整备kg | susp 悬架 | damp 底盘电控 | wheel 轮毂 | adas 智驾档(引用 profiles)
  kwh 官方电耗 | winter 冬测达成 | erel 亏电油耗L | v2l 外放电kW | wb 轴距
  frunk 前备箱L | trunk 后备箱L | bed 床车口径 | seats 座椅 | bags 气囊数
  chip 座舱芯片 | scr 屏幕 | spk 扬声器 | f1..f4 舒适档(引用 profiles) | gate 门槛
  ev 默认证据级(A/B) | conf 冲突/待核标注 | ann 官网页annotation | note 备注
"""
import copy

# 智驾档位 profiles（A1/A2/A3 落分依据）
ADAS = {
    # 三件套齐配（ACC+并线+AEB）+ 城区高速NOA现货 + 激光
    "h5_full":   dict(acc=1, bsd=1, aeb=1, noa="city", lidar=1, ev="A", note="千里浩瀚H5+激光"),
    # 三件套齐 + 高速NOA（无城区）
    "hwy_noa":   dict(acc=1, bsd=1, aeb=1, noa="hwy", lidar=0, ev="A", note="高速NOA"),
    # ACC+AEB具备，并线未标注△（v3.4 ⚠️ 来源）
    "acc_nobsp": dict(acc=1, bsd=None, aeb=1, noa="none", lidar=0, ev="B", note="并线未标注△"),
    # 基础L2 + 并线△ + 城区NOA激光版（27/28感知）
    "laser_city": dict(acc=1, bsd=1, aeb=1, noa="city", lidar=1, ev="B", note="激光+城区NOA，并线推定△"),
    # 激光+8650端到端但城区领航待OTA（Lafa5 2026款 Max/Ultra：高速NAP+通勤CNAP+记忆泊车现货）
    "laser_city_ota": dict(acc=1, bsd=None, aeb=1, noa="hwy", lidar=1, ev="B",
                           note="激光+8650，高速NAP+记忆泊车现货、城区领航待OTA△，并线未标注△"),
    # 视觉版高速领航+盲区监测齐（深蓝天枢/华为ADS SE）
    "vision_hwy": dict(acc=1, bsd=1, aeb=1, noa="hwy", lidar=0, ev="A", note="高速领航+并线✅"),
    # 全系AEB+BSD齐，Plus档=LCC+泊车
    "mona_plus": dict(acc=1, bsd=1, aeb=1, noa="none", lidar=0, ev="A", note="AEB+BSD齐，LCC+泊车"),
    "mona_max":  dict(acc=1, bsd=1, aeb=1, noa="city", lidar=0, ev="A", note="图灵+NGP城高泊"),
    # 华为乾崑 ADS SE（高速NCA+LCC+泊车）
    "ads_se":    dict(acc=1, bsd=1, aeb=1, noa="hwy", lidar=0, ev="A", note="乾崑ADS SE高速NCA"),
    # 华为乾崑 ADS 4 Pro + 激光
    "ads_pro":   dict(acc=1, bsd=1, aeb=1, noa="city", lidar=1, ev="A", note="乾崑ADS 4 Pro+激光"),
    # 深蓝AI激光智能辅助驾驶（27传感器：1激光+3 4D毫米波+12超声波+11摄像头，城区/高速/泊车，官方三件套实锤）
    "ai_laser":  dict(acc=1, bsd=1, aeb=1, noa="city", lidar=1, ev="A", note="AI激光27传感器，城区/高速NOA+泊车"),
    # 天神之眼C（DiPilot100：ACC/BSD/AEB+高快领航）
    "tsc":       dict(acc=1, bsd=1, aeb=1, noa="hwy", lidar=0, ev="A", note="天神之眼C"),
    # 天神之眼B激光版（DiPilot300 城市NOA）
    "tsb_laser": dict(acc=1, bsd=1, aeb=1, noa="city", lidar=1, ev="A", note="天神之眼B激光"),
    # 基础DiPilot（ACC+AEB具备，BSD未见逐款标注△）
    "dipilot_base": dict(acc=1, bsd=None, aeb=1, noa="none", lidar=0, ev="B", note="基础DiPilot，BSD待核△"),
    # XNGP 全系（高速+城市领航，双/三图灵）
    "xngp":      dict(acc=1, bsd=1, aeb=1, noa="city", lidar=0, ev="A", note="XNGP城高+图灵"),
    # 特斯拉基础AP（ACC+车道辅助，无NOA/并线推定）
    "tesla_ap":  dict(acc=1, bsd=None, aeb=1, noa="none", lidar=0, ev="A", note="基础AP，无FSD"),
    # GSD 智驾辅助（ACC+LCC+AEB+泊车；并线官网未单列△）
    "gsd":       dict(acc=1, bsd=None, aeb=1, noa="none", lidar=0, ev="B", note="GSD，并线未单列△"),
    # 文远知行端到端+192线激光
    "wenyuan":   dict(acc=1, bsd=1, aeb=1, noa="city", lidar=1, ev="B", note="激光+端到端，并线推定△"),
    # 千里浩瀚 H3（ACC/车道居中/AEB/泊车/高速NOA）
    "h3":        dict(acc=1, bsd=1, aeb=1, noa="hwy", lidar=0, ev="A", note="千里浩瀚H3"),
    # 仅定速巡航+360影像（无ACC）
    "cruise_only": dict(acc=0, bsd=0, aeb=0, noa="none", lidar=0, ev="A", note="无ACC"),
    # 无L2（4摄像头基础）
    "no_l2":     dict(acc=0, bsd=0, aeb=0, noa="none", lidar=0, ev="A", note="无L2"),
    # Momenta R7 激光（高阶包限时免费）
    "momenta":   dict(acc=1, bsd=1, aeb=1, noa="city", lidar=1, ev="A", note="Momenta R7激光"),
    # 天枢领航基础版 L2（启源Q06 越享）
    "tianshu_base": dict(acc=1, bsd=None, aeb=1, noa="none", lidar=0, ev="B", note="天枢领航基础，Ultra选装待核△"),
    # 双地平线J6M 天枢领航（高速/城区/车位到车位）
    "tianshu_pro": dict(acc=1, bsd=1, aeb=1, noa="city", lidar=1, ev="A", note="天枢领航Pro激光"),
    # 蔚来系入门不阉割（全速ACC+NOP+自动变道+泊车）
    "firefly_l2": dict(acc=1, bsd=1, aeb=1, noa="hwy", lidar=0, ev="A", note="全系L2入门不阉割"),
}

# 舒适档 profiles（F1/F2/F3 落分依据）
COMFORT = {
    "full_front":  dict(heat=1, vent=1, msg_f=1, msg_r=0, ev="A"),      # 前排三样
    "front_rear":  dict(heat=1, vent=1, msg_f=1, msg_r=1, ev="A"),      # 前排三样+后排
    "heat_vent":   dict(heat=1, vent=1, msg_f=0, msg_r=0, ev="A"),      # 前排通风加热
    "heat_only":   dict(heat=1, vent=0, msg_f=0, msg_r=0, ev="A"),      # 仅前排加热
    "none":        dict(heat=0, vent=0, msg_f=0, msg_r=0, ev="A"),      # 无
    "zero_g_full": dict(heat=1, vent=1, msg_f=1, msg_r=1, zero_g=1, ev="A"),  # 双零重力+按摩
}

SERIES = {}

# ══════════════════════ A线 · 零跑Lafa5（2027款5版 + 515Max修正行） ══════════════════════
SERIES["lafa5-2027"] = dict(
    site_series="lafa5", gen="2027款", energy="纯电", band="10-15万", ev="A",
    common=dict(volts=800, charge_min=16, integration="六合一", motor_kw=185, rwd=1, zero100=6.06,
                supplier="mix", chem="LFP", susp="麦弗逊+多连杆", damp="FSD全系", wheel="19寸铝圈",
                kwh=None, winter=None, v2l=3.3, wb=2735, frunk=0, trunk=435, bed="无纯平验证",
                seats=5, bags=None, chip="8295P", scr="17.3英寸3K+50英寸AR-HUD", spk=14,
                comfort="zero_g_full", atmo=256, f4=3.5),
    sources=["CCTV.auto 11-30", "腾讯广州车展稿11-28", "经济观察报11-27", "网易11-27", "太平洋经销商11月"],
    trims=[
        dict(name="2027款 560Pro", slug="lafa5-560pro", p0=10.58, price_note="限时10.28（2026-11-28经销商行情）",
             gate="⚠️", adas="acc_nobsp", o=dict(bwh=60.8, rng=560, motor_kw=180, charge_min=21),
             conf=["560版是否全域800V存疑△（快充21min vs 16min）", "气囊/整备/CLTC电耗官方未披露△"]),
        dict(name="2027款 560Max", slug="lafa5-560max", p0=11.58, price_note="限时11.28（2026-11-28）",
             gate="⚠️", adas="laser_city", o=dict(bwh=60.8, rng=560, motor_kw=180, charge_min=21),
             conf=["560版是否全域800V存疑△", "并线辅助未逐项标注△（元戎智行28感知）"]),
        dict(name="2027款 640Pro", slug="lafa5-640pro", p0=11.18, price_note="限时10.88（2026-11-28）",
             gate="⚠️", adas="acc_nobsp", o=dict(bwh=69.7, rng=640)),
        dict(name="2027款 640Max", slug="lafa5-640max", p0=12.18, price_note="限时11.88（2026-11-28）",
             gate="⚠️", adas="laser_city", o=dict(bwh=69.7, rng=640),
             conf=["并线辅助未逐项标注△"]),
        dict(name="2027款 630Ultra", slug="lafa5-630ultra", p0=13.18, price_note="限时12.88（2026-11-28）",
             gate="⚠️", adas="laser_city", o=dict(bwh=69.7, rng=630, supplier="ningde"),
             conf=["并线辅助未逐项标注△"], note="宁德时代全系唯一单供；4490mm+运动套件+仿麂皮座舱；Ultra可选20寸锻造轮毂"),
    ],
)
SERIES["lafa5-2026"] = dict(
    site_series="lafa5", gen="2026款", energy="纯电", band="10-15万", ev="B",
    common=dict(volts=400, charge_min=30, integration=None, motor_kw=None, rwd=None, zero100=None,
                supplier="mix", chem="LFP", susp=None, damp=None, wheel=None,
                kwh=12.3, winter=None, v2l=3.3, wb=2735, frunk=0, trunk=435, bed="无纯平验证",
                seats=5, bags=None, chip=None, scr=None, spk=None,
                comfort=None, atmo=None, f4=None, c_only=1),
    sources=["汽车之家北京京密路店11-28", "群内11-07底稿（400V口径）", "MG4X与Lafa5统一口径证据清单11-07（电压已修正）"],
    trims=[
        dict(name="2026款 515Max（清库）", slug="lafa5-515max", p0=11.58, price_note="清库10.68（2026-11-20易车经销商口径，指导-0.9万）；清库售罄即止",
             gate="⚠️", adas=None, o=dict(bwh=None, rng=515, kwh=12.3),
             conf=["⚠️ v3.4池内P0=9.78万实为515Plus起售价，515Max指导11.58万/清库10.68万（A线PART0、C线交叉确证）",
                   "⚠️ 电压口径修正：2026款为400V平台（110kW级快充），v3.4旧底稿『全系800V』记载有误——C2/C5已按400V修正",
                   "清库行：2027款11-27已上市"],
             ann="价格与电压双口径修正待v3.5重估：P0应按11.58万指导价；C2/C5按400V修正",
             note="激光雷达+8650（池内A=3.69口径沿用）；四家电芯混供（C1×0.85口径）"),
    ],
)

# ══════════════════════ A线 · 20万+档 12车系 ══════════════════════
SERIES["zeekr-007-2026"] = dict(
    site_series="zeekr-007", gen="2026款", energy="纯电", band="20万+", ev="B",
    common=dict(volts=900, charge_min=None, integration="900V SiC高性能电驱（几合一数字官方未公布△）", motor_kw=None, rwd=1, zero100=None,
                supplier="second", chem=None, susp=None, damp="CCD电磁减振+闭式（全封闭）空悬（全系标配与否两说△）", wheel="铝圈",
                kwh=None, winter=None, v2l=None, wb=None, frunk=None, trunk=None, bed="无纯平验证",
                seats=5, bags=None, chip="骁龙8295（ZEEKR AI OS7）", scr=None, spk=23,
                comfort="front_rear", atmo=256, f4=3.5, hw_adas=dict(noa="city", lidar=1, chip="千里浩瀚H7 Thor-U 700TOPS+126线激光", ev="A")),
    sources=["极氪官网12-05实时页", "车主之家11-25", "汽车之家经销商11-12", "中国经济网11-12横评", "A线补采2026-12-05"],
    trims=[
        dict(name="2026款 后驱Max 103kWh", slug="zeekr-007-103rwd-max", p0=22.39, price_note="指导价（2026-11-25车主之家）",
             gate="✅", adas="h5_full", o=dict(bwh=103, rng=905, charge_c=6.0)),
        dict(name="2026款 四驱Max 75kWh", slug="zeekr-007-75awd-max", p0=23.39, price_note="指导价（2026-11-25）",
             gate="✅", adas="h5_full", o=dict(bwh=75, rng=635, rwd=0, charge_c=5.5)),
        dict(name="2026款 四驱Ultra 103kWh", slug="zeekr-007-103awd-ultra", p0=24.39, price_note="指导价（2026-11-25）",
             gate="✅", adas="h5_full", o=dict(bwh=103, rng=800, rwd=0, charge_c=6.0)),
    ],
    note="池内『75后驱（权益19.39）』为v3.4冻结行；11月多数地区正价销售、娄底等地现金优惠1.0-1.5万",
)
SERIES["titan7ev-2026"] = dict(
    site_series="titan7", gen="2026款", energy="纯电", band="20万+", ev="A",
    common=dict(volts=1000, charge_min=5, integration="超级e平台（1000V，几合一数字官方未公布△；同源e平台3.0 Evo=十二合一实锤）", motor_kw=300, rwd=1, zero100=5.2,
                supplier="first", chem="二代刀片LFP", susp="双叉臂+五连杆", damp="云辇-C全系+预瞄", wheel="铝圈",
                kwh=None, winter=None, v2l=None, wb=2920, frunk=201, trunk=1030, bed="放倒1940L有落差口径",
                seats=5, bags=None, chip="联发科D9000（DiLink 150体系口径△）", scr="15.6中控+26英寸W-HUD（7屏）", spk=14,
                comfort="front_rear", atmo=0, f4=3.5, charge_c=10,
                hw_adas=dict(noa="none", lidar=0, chip="基础L2标配（天神之眼B激光版选装1.2万：Orin-X 254TOPS+192线激光）", ev="B")),
    sources=["比亚迪官方超级e平台新闻稿25-03-17", "方程豹官网配置表12-05", "新浪11-25", "A线补采2026-12-05"],
    trims=[
        dict(name="755km后驱闪充版", slug="titan7ev-755rwd", p0=20.98, price_note="指导价（多源20.98；单源21.98△）",
             gate="⚠️", adas="dipilot_base", o=dict(bwh=105.7, rng=755),
             conf=["755版价格两说（20.98多源/21.98单源）△", "整备/气囊/电耗/V2L未披露△", "天神之眼B选装1.2万（基础L2标配）"]),
        dict(name="675km四驱闪充版", slug="titan7ev-675awd", p0=23.98, price_note="指导价（2026-11）",
             gate="⚠️", adas="dipilot_base", o=dict(bwh=92, rng=675, rwd=0, motor_kw=515, zero100=4.5, spk=20),
             conf=["整备/气囊/电耗/V2L未披露△"], note="双电机515kW；帝瓦雷20扬"),
    ],
    note="1000V+10C为独立代际档（v3.5-P1 C2新阶梯，A 级确证）；云辇-C为电控可变阻尼类非磁流变；池内675后驱为v3.4冻结行",
)
SERIES["gwm-h10-2026"] = dict(
    site_series="gwm-h10", gen="2026款", energy="插混", band="20万+", ev="A",
    common=dict(volts=400, charge_min=15, integration="第二代Hi4性能版电混四驱（几合一未公布△）", motor_kw=440, rwd=0, zero100=4.9,
                supplier="second", chem="蜂巢LFP", rng_elec=232, rng_total=1404, erel=6.6,
                susp="双叉臂+五连杆", damp="EDC电磁减振+阻尼预瞄（全系无空悬✅确认无）", wheel="铝圈",
                kwh=None, winter=None, v2l=None, wb=3000, frunk=0, trunk=None, bed="多模式放倒",
                seats=5, bags=7, chip="骁龙8295（Coffee OS 3+Coffee GPT）", scr="15.6中控+29英寸SR-HUD", spk=12,
                comfort="front_rear", atmo=0, f4=3.5,
                adas="h5_full", hw_adas=dict(noa="city", lidar=1, chip="Coffee Pilot 3 激光1颗27传感（芯片算力官方未公布△）", ev="A")),
    sources=["哈弗官网配置表12-05", "网易11-29", "汽车之家车家号26-08-05", "A线补采2026-12-05"],
    trims=[
        dict(name="Pro 六座", slug="gwm-h10-pro-6seat", p0=21.18, price_note="指导价（限时换新价随上市权益期）",
             gate="✅", o=dict(seats=6, curb=2570)),
        dict(name="Max 六座", slug="gwm-h10-max-6seat", p0=22.18, price_note="指导价",
             gate="✅", o=dict(seats=6, curb=2570)),
        dict(name="Ultra 六座", slug="gwm-h10-ultra-6seat", p0=23.18, price_note="指导价",
             gate="✅", o=dict(seats=6, spk=21, curb=2570), note="后排娱乐屏+21扬Coffee AI Sound"),
    ],
    note="第二代Hi4性能版440kW/722N·m；整备2510kg（五座）/2570kg（六座）官方配置表实锤回填（A线补采）；EDC为电磁/电控可变阻尼类非磁流变；池内五座Max为v3.4冻结行；V2L功率未披露△",
)
SERIES["n70-2026"] = dict(
    site_series="n70", gen="2026款", energy="增程", band="20万+", ev="A",
    common=dict(volts=400, charge_min=18, integration="昆仑1.5T增程器+电驱（几合一未公布△）", motor_kw=210, rwd=1, zero100=7.9,
                supplier="second", chem=None, rng_elec=351, rng_total=1351, erel=5.7,
                susp=None, damp=None, wheel="铝圈", kwh=None, winter=None, v2l=None,
                wb=2950, frunk=0, trunk=1203, bed="2.58m纯平地板+5根超长滑轨", seats=5, bags=9,
                chip="第三代骁龙8（澎湃OS）", scr=None, spk=None, comfort="front_rear", atmo=0, f4=3.5,
                adas="h5_full", hw_adas=dict(noa="city", lidar=1, chip="Thor-U 700TOPS+禾赛AT128激光+HAD终身免费", ev="A")),
    sources=["网易26-09-07上市稿", "小米官网12-05", "搜狐12-04", "A线补采2026-12-05"],
    trims=[
        dict(name="Max 四驱", slug="n70-max", p0=23.99, price_note="指导价（2026-11）",
             gate="✅", o=dict(rng_elec=505, rng_total=1461, bwh=76, chem="三元锂", rwd=0, motor_kw=310, zero100=5.5,
                    damp="空气悬架+CDC（单腔△/五挡可调两说，仅Max）"),
             conf=["电池供应商未披露△", "V2L未披露△", "400V级△", "空悬腔数两说△（单腔 vs 五挡可调）"]),
    ],
    note="10月增程+中大型SUV双料销冠14,545辆；Pro无空悬；后向固态激光1-2颗两说△；池内Pro为v3.4冻结行（池内400V级△口径）",
)
SERIES["xiaomi-su7-2026"] = dict(
    site_series="xiaomi-su7", gen="2026款", energy="纯电", band="20万+", ev="B",
    common=dict(volts=800, charge_min=None, integration="超级电机V6/V6s（几合一数字官方未公布△）", motor_kw=None, rwd=1, zero100=None,
                supplier="second", chem=None, susp=None, damp=None, wheel="铝圈",
                kwh=None, winter=None, v2l=None, wb=3000, frunk=105, trunk=493, bed="无纯平验证",
                seats=5, bags=None, chip="骁龙8295（门店稿口径；第三代骁龙8两说△）", scr=None, spk=None, comfort="front_rear", atmo=256, f4=3.5,
                adas="h5_full", hw_adas=dict(noa="city", lidar=1, chip="Thor-U 700TOPS+激光1颗+Xiaomi HAD", ev="A")),
    sources=["小米发布会通稿", "新浪门店稿12-02/12-04", "池内v3.4底稿", "汽车之家2026-11", "A线补采2026-12-05"],
    trims=[
        dict(name="Pro", slug="xiaomi-su7-pro", p0=24.99, price_note="指导价（2026款）",
             gate="✅", o=dict(rng=902, kwh=12.2, volts=400, damp="闭式双腔空悬+CDC（Pro配空悬为媒体口径△）"),
             conf=["⚠️ 电压口径修正：标准版486V/752V两说、Pro峰值752V（神行94.3kWh）——均非800V，按400V级保守落分待官网复核",
                   "Pro空悬与倍率未获官方口径△"]),
        dict(name="Max 四驱", slug="xiaomi-su7-max", p0=30.39, price_note="指导价",
             gate="✅", o=dict(rng=835, rwd=0, zero100=3.08, kwh=13.4, damp="闭式双腔空悬+CDC", volts=800, charge_c=5.2),
             note="897V+5.2C（麒麟二代101/101.7kWh，12min 10-80%）——按800V档+5.2C子档落分"),
        dict(name="Ultra", slug="xiaomi-su7-ultra", p0=52.99, price_note="指导价起", band="50万+",
             gate="✅", o=dict(spk=None, volts=800, charge_c=5.2), note="897V+5.2C（麒麟II 93.7kWh）；空悬未获官方口径△；性能线另一产品层级"),
        dict(name="Ultra 竞速套装", slug="xiaomi-su7-ultra-race", p0=62.99, price_note="指导价", band="50万+",
             gate="✅", o=dict(volts=800, charge_c=5.2), note="Ultra+竞速套件"),
    ],
    note="⚠️ 池内标准版『全系800V』口径不成立（486V/752V两说△）——标准版为池内冻结行，C2分档修正随v3.5重估；整备1980-2205kg（百科口径△）；V2L待核△；11月权益3年0息",
)
SERIES["xiaomi-yu7-2026"] = dict(
    site_series="xiaomi-yu7", gen="2025-2026款", energy="纯电", band="20万+", ev="B",
    common=dict(volts=800, charge_min=None, integration="V6s Plus超级电机（几合一未公布△）", motor_kw=None, rwd=1, zero100=None,
                supplier="second", chem=None, susp=None, damp=None, wheel="铝圈",
                kwh=None, winter=None, v2l=6.6, wb=3000, frunk=None, trunk=None, bed="1758L放倒",
                seats=5, bags=None, chip="第三代骁龙8（百科口径；8295两说△）", scr=None, spk=None, comfort="front_rear", atmo=256, f4=3.5,
                adas="h5_full", hw_adas=dict(noa="city", lidar=1, chip="Thor 700TOPS+激光+Xiaomi HAD", ev="A"), charge_c=5.2),
    sources=["中国质量网26-06-27上市稿", "易车26-06-26", "百科YU7长续航版", "A线补采2026-12-05"],
    trims=[
        dict(name="2025款 长续航版", slug="xiaomi-yu7-longrange", p0=25.35, price_note="指导价",
             gate="✅", o=dict(zero100=5.88, damp=None), conf=["标准/长续航版无空悬（车高1608mm侧面确证）"]),
        dict(name="2025款 Pro 四驱", slug="xiaomi-yu7-pro", p0=27.99, price_note="指导价",
             gate="✅", o=dict(rwd=0, zero100=4.27, damp="闭式双腔空悬+CDC（官方发布稿：超40%高低刚度差）")),
        dict(name="2025款 Max 四驱", slug="xiaomi-yu7-max", p0=32.99, price_note="指导价",
             gate="✅", o=dict(rwd=0, zero100=3.23, bwh=101.7, damp="闭式双腔空悬+CDC")),
        dict(name="2026款 GT", slug="xiaomi-yu7-gt", p0=38.99, price_note="指导价（新性能版）",
             gate="✅", o=dict(charge_c=None, damp=None), conf=["GT空悬/倍率未获公开口径△"]),
    ],
    note="池内标准版为v3.4冻结行；全系800V+5.2C（含96.3kWh标准/长续航版；2026款73kWh版倍率未公布△）；Pro/Max闭式双腔空悬✅",
)
SERIES["datangev-2026"] = dict(
    site_series="datangev", gen="2026款", energy="纯电", band="20万+", ev="A",
    common=dict(volts=1000, charge_min=5, integration="超级e平台（1000V，几合一未公布△；同源e平台3.0 Evo=十二合一实锤）", motor_kw=300, rwd=1, zero100=7.8,
                supplier="first", chem="二代刀片LFP", susp="双叉臂+五连杆", damp="云辇-A双腔空悬全系+预瞄", wheel="20寸铝圈",
                kwh=None, winter=None, v2l=None, wb=3130, frunk=252, trunk=None, bed="七座+1838L",
                seats=7, bags=None, chip="联发科D9000（DiLink 150体系口径△）", scr="15.6中控", spk=27,
                comfort="zero_g_full", atmo=0, f4=3.5, charge_c=10,
                adas="tsb_laser", hw_adas=dict(noa="city", lidar=1, chip="Orin-X 254TOPS+192线激光（DiPilot 300 5.0）", ev="A")),
    sources=["比亚迪官网", "发布会通稿", "unified-spec-v32-10cars底稿", "A线补采2026-12-05"],
    trims=[
        dict(name="950KM后驱激光旗舰型", slug="datangev-950-flagship", p0=26.99, price_note="指导价（2026-11-30核实）",
             gate="✅", o=dict(bwh=130.1, motor_kw=370, zero100=6.2, rng=950)),
        dict(name="850KM四驱激光旗舰型", slug="datangev-850-awd", p0=28.99, price_note="指导价",
             gate="✅", o=dict(rng=850, rwd=0, motor_kw=585, zero100=3.9)),
        dict(name="大唐盛世版", slug="datangev-shengshi", p0=30.99, price_note="指导价（顶配满配）",
             gate="✅", o=dict(spk=27), note="四门电吸+电动踏板等",
             conf=["动力口径两说△：950后驱370kW vs 850四驱585kW，待核"]),
    ],
    note="后轮转向±7°+蟹行；27扬帝瓦雷全系口径；气囊/整备/电耗/V2L未披露△；1000V按800V满分口径△",
)
SERIES["lixiang-i6-2026"] = dict(
    site_series="lixiang-i6", gen="2026款", energy="纯电", band="20万+", ev="A",
    common=dict(volts=800, charge_min=10, integration="连山电驱自研SiC 93.08%（几合一未公布△）", motor_kw=None, rwd=1, zero100=None,
                supplier="second", chem="连山5C LFP", rng=780, susp="双叉臂+五连杆全铝", damp="双腔魔毯空悬+CDC全系",
                wheel="铝圈", kwh=14.0, winter=70, v2l=3.5, wb=3000, frunk=None, trunk=724, bed="1.83m床车平躺",
                seats=5, bags=9, chip="8797", scr="29英寸6K", spk=20, comfort="zero_g_full", atmo=256, f4=3.5, charge_c=5,
                adas="h5_full", hw_adas=dict(noa="city", lidar=1, chip="马赫M100 1280TOPS+车顶激光", ev="A")),
    sources=["B线《理想i6及理想L6打分口径参数清单》2026-11-28", "本轮A线复核"],
    trims=[
        dict(name="四驱（+2万选装）", slug="lixiang-i6-awd", p0=26.98, price_note="后驱24.98+2万选装（权益23.98，权益期至11-30）",
             gate="✅", o=dict(rwd=0, rng=710), note="四驱公告电耗14.7kWh；整备2585kg"),
    ],
    note="池内后驱为v3.4冻结行；96kWh电芯欣旺达口径△存疑；高速侧向支撑一般口碑",
)
SERIES["lixiang-l6-2026"] = dict(
    site_series="lixiang-l6", gen="新一代", energy="增程", band="20万+", ev="A",
    common=dict(volts=400, charge_min=12, integration="1.5T增程器+前后双电机（几合一未公布△）", motor_kw=300, rwd=0, zero100=5.4,
                supplier="first", chem="LFP", rng_elec=300, rng_total=1250, erel=7.1,
                susp="双叉臂+五连杆全铝", damp="双阀CDC（无空悬✅确认无）", wheel="铝圈",
                kwh=None, winter=None, v2l=None, wb=2920, frunk=0, trunk=1073, bed="放倒1528L",
                seats=5, bags=9, chip="骁龙8797", scr=None, spk=None, comfort="zero_g_full", atmo=0, f4=3.5,
                adas="h5_full", hw_adas=dict(noa="city", lidar=1, chip="马赫M100 1280TOPS+激光", ev="A")),
    sources=["腾讯新闻26-11-16试驾", "B线底稿2026-11-28", "A线补采2026-12-05"],
    trims=[],
    note="Ultra单版本为池内v3.4冻结行；扬声器数量未获口径△；V2L未查到官方口径△；权益至高2.7万（截止两说△）",
)
SERIES["model3-2026"] = dict(
    site_series="model-3", gen="2026款", energy="纯电", band="20万+", ev="A",
    common=dict(volts=400, charge_min=None, integration="三合一（行业通识：电机+逆变器+减速器，官方未标△）", motor_kw=194, rwd=1, zero100=6.1,
                supplier="second", chem="LFP", rng=634, susp=None, damp=None, wheel="铝圈",
                kwh=None, winter=None, v2l=0, wb=2875, frunk=88, trunk=594, bed="无纯平验证",
                seats=5, bags=None, chip="AMD Ryzen（16GB+256GB）", scr="15.4中控+8后排屏", spk=None,
                comfort="heat_vent", atmo=256, f4=3.5,
                adas="tesla_ap", hw_adas=dict(noa="none", lidar=0, chip="HW4.0双FSD芯片720TOPS（300-500TOPS预估口径两说△）", ev="A")),
    sources=["tesla.cn官网 2026-11-30实时页"],
    trims=[
        dict(name="长续航后驱", slug="model-3-longrange-rwd", p0=25.95, price_note="官网指导价（2026-11-30）",
             gate="⚠️", o=dict(rng=830, zero100=5.2, motor_kw=225, chem="三元锂", bwh=78.4)),
        dict(name="长续航全驱", slug="model-3-longrange-awd", p0=28.55, price_note="官网指导价",
             gate="⚠️", o=dict(rng=753, rwd=0, zero100=3.8, motor_kw=331, chem="三元锂")),
        dict(name="高性能全驱", slug="model-3-performance", p0=33.95, price_note="官网指导价",
             gate="⚠️", o=dict(rng=647, rwd=0, zero100=3.1, motor_kw=343, chem="三元锂", damp="连续可变阻尼", wheel="19寸曲速")),
    ],
    note="增强辅助3.2万/FSD 6.4万选装（不计标配分）；400V口径✅；无V2L硬计1.0✅；整备1772-1828kg；气囊总数未披露△",
)
SERIES["n90-2026"] = dict(
    site_series="n90", gen="2026款", energy="增程", band="20万+", ev="A",
    common=dict(volts=400, charge_min=18, integration="昆仑1.5T增程器+前210kW+后100kW感应（几合一未公布△）", motor_kw=310, rwd=0, zero100=5.9,
                supplier="second", chem="三元锂", rng_elec=464, rng_total=1705, erel=6.26, bwh=76,
                susp="双叉臂+多连杆", damp="单腔空气悬架+CDC全系（易车26-11-24试驾实锤）", wheel="21寸铝圈",
                kwh=None, winter=None, v2l=None, wb=3080, frunk=0, trunk=577, bed="放倒1831L",
                seats=7, bags=12, chip="第三代骁龙8（澎湃OS）", scr="25扬声器+6.9英寸后排屏", spk=25,
                comfort="front_rear", atmo=0, f4=3.5,
                adas="h5_full", hw_adas=dict(noa="city", lidar=1, chip="Thor 700TOPS+激光雷达2颗（前AT128+后向固态）+HAD", ev="A")),
    sources=["新浪/搜狐FAQ 11月", "百度百科工信部申报口径（露营版）"],
    trims=[
        dict(name="Max 探索版（5座升顶露营）", slug="n90-tansuoban", p0=29.99, price_note="指导价（预售29.99直降口径；首销权益10-7止）",
             gate="✅", o=dict(seats=5, rng_elec=462, rng_total=1688, erel=6.28, curb=2840, trunk=1553),
             conf=["纯电续航两说△（464多源/370单源，Max口径；探索版462）", "V2L未披露△"],
             note="30吋巨幕投影+舒享地暖+1.7㎡木纹+壁橱化妆间；车高1925mm"),
    ],
    note="Max 7座版为池内v3.4冻结行；12气囊含前排中间+后排中央；整备2800kg",
)
SERIES["modely-2026"] = dict(
    site_series="model-y", gen="2026款", energy="纯电", band="20万+", ev="A",
    common=dict(volts=400, charge_min=None, integration="三合一（行业通识：电机+逆变器+减速器，官方未标△）", motor_kw=220, rwd=1, zero100=5.9,
                supplier="second", chem="LFP", rng=593, susp=None, damp=None, wheel="铝圈",
                kwh=None, winter=None, v2l=0, wb=2900, frunk=0, trunk=822, bed="放倒2022L（电动放倒P3=5.0口径）",
                seats=5, bags=None, chip="AMD Ryzen", scr="15.4中控", spk=None,
                comfort="heat_vent", atmo=0, f4=3.5,
                adas="tesla_ap", hw_adas=dict(noa="none", lidar=0, chip="HW4.0双FSD芯片720TOPS（两说△）", ev="A")),
    sources=["tesla.cn官网 2026-11-30实时页", "池内v3.4底稿"],
    trims=[
        dict(name="改款长续航后驱", slug="model-y-longrange-rwd-2026", p0=28.85, price_note="官网指导价",
             gate="⚠️", o=dict(zero100=None, motor_kw=306, chem="三元锂", rng=821)),
        dict(name="长续航全驱", slug="model-y-longrange-awd", p0=31.35, price_note="官网指导价",
             gate="⚠️", o=dict(rwd=0, chem="三元锂", rng=784)),
        dict(name="Model Y L（6座）", slug="model-y-l", p0=33.90, price_note="官网指导价",
             gate="⚠️", o=dict(seats=6), note="Premium AWD可选7座"),
        dict(name="高性能全驱", slug="model-y-performance", p0=36.90, price_note="官网指导价",
             gate="⚠️", o=dict(rwd=0, motor_kw=635, zero100=3.5, chem="三元锂")),
    ],
    note="池内后驱为v3.4冻结行；无V2L硬计1.0✅；400V；整备1921kg；气囊数未披露△",
)
