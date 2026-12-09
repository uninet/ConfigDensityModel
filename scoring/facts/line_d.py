# -*- coding: utf-8 -*-
"""
官网落分事实库 · line_d（D线·2026新车补充建库批，2026-12-09）
================================================
来源（shared/，2026-12-09 二轮证据底稿）：
  A线批《15万以下候选逐款证据底稿_并行搜索员A_20261209.md》（18款+4项年款缺口核查）
  B线批《2026新车15万以上候选_逐款证据底稿_并行搜索员B_20261209.md》（26款）
用途：autofill.py --line ALL 追加 D 线落分；缺证据项字段留 None，严格按「缺证据不赋分（3.0△ 中性）」处理。
价格：一律官方指导价为 P0 分母；限时权益价入 price_note；仅区间价者按区间端点落分并标 △。
年款覆写说明：
  - 小米SU7 2026款：本线追加 2026款标准版（21.99），Pro/Max/Ultra 链条沿用 line_a（保留版本链条）；
  - Model Y 2026款：池内已有 2026 长续航后驱版本链条（site/trim/model-y-longrange-rwd-2026），
    本轮仅核价 26.35–31.35 与池口径一致、无新参数证据——不重建，池行冻结（INDEX 备注）；
  - 零跑C10 2027款：line_c2.c10-2027 已含 2027 款+2026 清库全链条，二轮证据（81.9kWh 双供/激光版8295P/FSD全系）
    与现口径一致——不重建（INDEX 备注）；
  - MG4 2026款：与 facts mg4-2026 口径核对一致（42.8/53.95kWh→437/530km、半固态安芯版）——不重建（INDEX 备注）；
  - iCAR 超级V23 2027款：facts 原无 V23 键 → 本线全新增（icv23-2027）。
"""
import line_a as FA

# ── 新增智驾档位 profiles（D线） ──
FA.ADAS["ads5_pro"] = dict(acc=1, bsd=1, aeb=1, noa="city", lidar=1, ev="A",
                           note="乾崑ADS5（L3架构）+激光，城区/高速NCA+车位到车位")
FA.ADAS["h7"] = dict(acc=1, bsd=1, aeb=1, noa="city", lidar=1, ev="A",
                     note="千里浩瀚H7/G-ASD 4.1：Thor-U 700TOPS+激光，城高NOA+车位到车位")

SERIES = {}

# ════════════════ 15万以下批（搜索员A底稿） ════════════════

SERIES["bozhi3x-2026"] = dict(
    site_series="bozhi3x", gen="2026款", energy="纯电", band="10-15万", ev="A",
    common=dict(volts=400, charge_min=24, integration=None, motor_kw=150, rwd=0, zero100=None,
                supplier="unknown", chem="LFP", susp="麦弗逊+扭力梁", damp=None, wheel=None,
                kwh=12.5, winter=96.42, v2l=6, wb=2765, frunk=0, trunk=None,
                bed="无纯平验证", seats=5, bags=None, chip="8155", scr="14.6英寸+8.8仪表", spk=None,
                comfort="heat_vent", atmo=0, f4=3.5,
                adas="momenta", hw_adas=dict(noa="city", lidar=1, chip="禾赛ATX+高通4nm+3×4D毫米波，Momenta R6", ev="A")),
    sources=["广汽丰田官网2026-11", "新浪FAQ 2026-12-04", "车知网2026-11-24", "太平洋汽车"],
    conf=["逐款价格按区间端点推定△（官网8款 10.98–15.98）", "气囊数未查得△",
          "⚠️ 2026-11-04召回100175辆（前悬架平衡杆拉杆螺母，S2026M0124V）"],
    trims=[
        dict(name="430 Air", slug="bozhi3x-430air", p0=10.98, price_note="指导价区间下限△（限时9.48起）", gate="⚠️",
             adas="no_l2", o=dict(bwh=50.03, rng=430), note="无领航（Toyota Pilot未配）"),
        dict(name="520 Pro 激光雷达版", slug="bozhi3x-520pro-laser", p0=12.98, price_note="区间中段推定△", gate="✅",
             o=dict(bwh=58.37, rng=520, motor_kw=150)),
        dict(name="610 Max", slug="bozhi3x-610max", p0=15.98, price_note="区间上限△", band="15-20万", gate="✅",
             o=dict(bwh=67.92, rng=610, motor_kw=165)),
    ],
    note="合资纯电销冠（连续13个月、累计15万台）；全系热泵+6kW V2L；高强钢>72%",
)
SERIES["miniev5-2026"] = dict(
    site_series="miniev5", gen="第五代", energy="纯电", band="10万以下", ev="A",
    common=dict(volts=400, charge_min=35, integration=None, motor_kw=30, rwd=1, zero100=None,
                supplier="unknown", chem="LFP神炼", susp=None, damp=None, wheel=None,
                kwh=8.9, winter=None, v2l=None, wb=2190, frunk=0, trunk=170,
                bed="后备箱838L扩展", seats=4, bags=2, chip=None, scr="10.1英寸（高配）", spk=None,
                comfort="none", atmo=0, f4=3.5,
                adas="no_l2", hw_adas=dict(noa="none", lidar=0, chip=None, ev="A")),
    sources=["五菱官网参数页2026-11-18", "易车经销商稿2026-11", "新浪2026-11-16", "汽车之家参数", "新浪FAQ 2026-12-04"],
    conf=["悬架形式官方未细列（微车惯例前麦弗逊后整体式）△"],
    trims=[
        dict(name="205km 臻享款", slug="miniev5-205zhenxiang", p0=4.48, price_note="指导价（2026-03-27上市）", gate="❌",
             o=dict(bwh=16.2, rng=205), note="快充仅臻享款0.58h；ESC为臻享款配置"),
        dict(name="301km 臻享款", slug="miniev5-301zhenxiang", p0=5.48, price_note="指导价", gate="❌",
             o=dict(bwh=25.1, rng=301, charge_min=35)),
    ],
    note="首次四门四座；累计销190万+；第三/四代老款3.68万起清仓；置换补贴后4.28万起",
)
SERIES["qq3ev-2026"] = dict(
    site_series="qq3ev", gen="2026款", energy="纯电", band="10万以下", ev="A",
    common=dict(volts=400, charge_min=17, integration=None, motor_kw=58, rwd=1, zero100=None,
                supplier="first", chem="LFP犀牛液冷（国轩高科电芯）", susp="麦弗逊+多连杆", damp=None, wheel="铝圈",
                kwh=10.8, winter=None, v2l=3.3, wb=2700, frunk=70, trunk=375,
                bed="放倒1450L", seats=5, bags=6, chip="8155", scr="15.6英寸2.5K", spk=None,
                comfort="none", atmo=0, f4=3.5,
                adas="hwy_noa", hw_adas=dict(noa="hwy", lidar=0, chip="地平线J6E 80TOPS（猎鹰500）+22传感器", ev="A")),
    sources=["汽车之家文章2026-11", "头条2026", "新浪FAQ 2026-12-04", "百度百科"],
    conf=["气囊6+贯穿侧气帘但逐款配置梯度未细列△", "⚠️ 车质网已有高压绝缘故障/转向失效类投诉（易车2026-11）"],
    trims=[
        dict(name="310 热爱版", slug="qq3ev-310reai", p0=5.89, price_note="限时一口价（2026-03-30成都上市）", gate="⚠️",
             adas="no_l2", o=dict(bwh=29.48, rng=310), note="猎鹰500需9000元智享升级包/2000元L2包"),
        dict(name="420 热爱版", slug="qq3ev-420reai", p0=7.89, price_note="限时一口价", gate="⚠️",
             adas="no_l2", o=dict(bwh=41.28, rng=420, v2l=6.6, kwh=11.0)),
        dict(name="420 摩登版", slug="qq3ev-420modeng", p0=8.89, price_note="2026-09-22增推", gate="✅",
             o=dict(bwh=41.28, rng=420, v2l=6.6, kwh=11.0), note="猎鹰500标配：高速NOA+100+场景泊车"),
    ],
    note="后驱+后多连杆（5-8万级罕见）、50:50轴荷、麋鹿76.5km/h；快充≤16.5min（2.11C）；1-10月累计77629辆",
)
SERIES["bentao-2026"] = dict(
    site_series="bentao", gen="五门版", energy="纯电", band="10万以下", ev="A",
    common=dict(volts=400, charge_min=30, integration=None, motor_kw=30, rwd=0, zero100=None,
                supplier="ningde", chem="LFP", susp=None, damp=None, wheel=None,
                kwh=None, winter=None, v2l=None, wb=2215, frunk=0, trunk=265,
                bed="放倒1052L+前排170°放平", seats=4, bags=2, chip=None, scr="10.1英寸", spk=None,
                comfort="heat_only", atmo=0, f4=3.5,
                adas="no_l2", hw_adas=dict(noa="none", lidar=0, chip=None, ev="A")),
    sources=["头条2026-10-28", "新浪2026-12-09", "新浪参数稿"],
    conf=["五门四座/五座两说△", "悬架形式未公布（A00惯例）△"],
    trims=[
        dict(name="222km 悦享", slug="bentao-222yuexiang", p0=4.49, price_note="限时3.99（权益至2026-12-31）", gate="❌",
             o=dict(bwh=16.97, rng=222)),
        dict(name="328km 悦享", slug="bentao-328yuexiang", p0=5.49, price_note="限时4.99", gate="❌",
             o=dict(bwh=27.19, rng=328), note="主驾电动6向+3档加热（高配）"),
    ],
    note="全系宁德时代；10月17887辆居纯电轿车榜第3；6项终身权益；CarPlay待2027 OTA",
)
SERIES["bingopro-2026"] = dict(
    site_series="bingopro", gen="", energy="纯电", band="10万以下", ev="B",
    common=dict(volts=400, charge_min=None, integration=None, motor_kw=65, rwd=0, zero100=None,
                supplier="unknown", chem="LFP", susp=None, damp=None, wheel=None,
                kwh=None, winter=None, v2l=None, wb=2560, frunk=0, trunk=380,
                bed="无纯平验证", seats=5, bags=None, chip=None, scr=None, spk=None,
                comfort="none", atmo=0, f4=3.5,
                adas="no_l2", hw_adas=dict(noa="none", lidar=0, chip=None, ev="B")),
    sources=["百度百科（2026-12更新）"],
    conf=["悬架形式未细列△", "气囊数未查得△", "旗舰款可选2000元升级包（AEB+泊车）*"],
    trims=[
        dict(name="330 尊享", slug="bingopro-330zunxiang", p0=5.68, price_note="指导价（2026-05-22上市）", gate="❌", o=dict(rng=330)),
        dict(name="403 旗舰", slug="bingopro-403qijian", p0=7.08, price_note="指导价", gate="⚠️", o=dict(rng=403),
             note="2026-11-24增推宁德时代电芯版"),
    ],
    note="8月零售14695辆；累计破10万台（2026-12-04）；0-50km/h约5.2s",
)
SERIES["t03-2026"] = dict(
    site_series="t03", gen="2026款", energy="纯电", band="10万以下", ev="B",
    common=dict(volts=400, charge_min=36, integration=None, motor_kw=55, rwd=0, zero100=None,
                supplier="ningde", chem="LFP", susp=None, damp=None, wheel=None,
                kwh=None, winter=None, v2l=None, wb=None, frunk=0, trunk=None,
                bed="无纯平验证", seats=4, bags=None, chip=None, scr="双大屏", spk=None,
                comfort="none", atmo=0, f4=3.5, curb=1190,
                adas="acc_nobsp", hw_adas=dict(noa="none", lidar=0, chip=None, ev="B")),
    sources=["新浪FAQ 2026-12-04"],
    conf=["悬架形式未细列△", "并线辅助未标注△", "气囊数未查得△", "冬季403版实测180–200km△"],
    trims=[
        dict(name="200 轻享", slug="t03-200qingxiang", p0=4.99, price_note="指导价（终端最高优惠9500元）", gate="❌",
             adas="no_l2", o=dict(rng=200), note="无快充"),
        dict(name="403 智驾版", slug="t03-403zhijia", p0=7.99, price_note="指导价", gate="⚠️",
             o=dict(rng=403, bwh=41.3, motor_kw=80), note="全系L2（5万级独一份）：ACC+车道保持+自动跟车；310版31.9kWh"),
    ],
    note="2026款全系宁德时代电芯（对比早期国轩）；三电终身质保（首任非营运）；高速>100km/h发飘口碑短板",
)
SERIES["aion-yplus-2026"] = dict(
    site_series="aion-yplus", gen="2026款", energy="纯电", band="10-15万", ev="B",
    common=dict(volts=400, charge_min=None, integration=None, motor_kw=None, rwd=0, zero100=None,
                supplier="unknown", chem="LFP", susp=None, damp=None, wheel=None,
                kwh=None, winter=None, v2l=None, wb=2750, frunk=0, trunk=None,
                bed="无纯平验证", seats=5, bags=None, chip=None, scr="14.6英寸", spk=None,
                comfort=None, atmo=0, f4=3.5,
                adas=None, hw_adas=dict(noa=None, lidar=0, chip=None, ev="B")),
    sources=["新浪FAQ 2026-08", "汽车之家参数"],
    conf=["年款官降4.6万；智驾基础与配置梯度官网物料未逐项标注△——依赖官网配置器补齐（二轮待办）"],
    trims=[
        dict(name="510 智享版", slug="aion-yplus-510zhixiang", p0=13.68, price_note="指导价；一口价8.98万（入门终端7.98起）", gate="⚠️", o=dict(rng=510)),
    ],
    note="2026-08-06上市年款；HiCar/Carlink标配",
)
SERIES["aion-ut-2026"] = dict(
    site_series="aion-ut", gen="UT Super 2026款", energy="纯电", band="10万以下", ev="A",
    common=dict(volts=400, charge_min=24, integration="夸克电驱", motor_kw=100, rwd=0, zero100=None,
                supplier="unknown", chem="LFP弹匣2.0", susp=None, damp=None, wheel=None,
                kwh=11.4, winter=None, v2l=None, wb=2750, frunk=0, trunk=440,
                bed="放倒1600L", seats=5, bags=None, chip=None, scr="14.6英寸+8.8仪表", spk=None,
                comfort="none", atmo=0, f4=3.5,
                adas="acc_nobsp", hw_adas=dict(noa="none", lidar=0, chip=None, ev="B")),
    sources=["汽车之家经销商页2026-11-26", "autocango 2026车型库", "埃安官网试驾稿2026-03", "ZOL"],
    conf=["V2L标配/选装两说△", "悬架形式未公布△", "气囊数未查得△"],
    trims=[
        dict(name="标准版 420", slug="aion-ut-420biaozhun", p0=8.99, price_note="指导价（2026-01-17上市口径）", gate="⚠️", o=dict(bwh=44.12, rng=420)),
        dict(name="sport版 420", slug="aion-ut-420sport", p0=9.38, price_note="指导价", gate="⚠️", o=dict(bwh=44.089, rng=420)),
    ],
    note="A0级越级轴距2750mm；全系热泵、215mm宽胎、V型侧气帘、71%高强钢；全系L2（ZOL口径）；快充24min",
)
SERIES["aion-rt-2026"] = dict(
    site_series="aion-rt", gen="2026款焕新", energy="纯电", band="10-15万", ev="A",
    common=dict(volts=400, charge_min=25, integration="非晶合金电驱", motor_kw=150, rwd=0, zero100=None,
                supplier="ningde", chem="LFP", susp=None, damp=None, wheel=None,
                kwh=10.8, winter=95, v2l=6, wb=2775, frunk=0, trunk=None,
                bed="无纯平验证", seats=5, bags=6, chip=None, scr="14.6英寸+8.88仪表", spk=None,
                comfort="heat_vent", atmo=0, f4=3.5, cd=0.208,
                adas="acc_nobsp", hw_adas=dict(noa=None, lidar=0, chip=None, ev="B")),
    sources=["埃安官网配置表2026-12-03", "新浪FAQ 2026", "官网双城实测", "微博大V实测转述"],
    conf=["悬架形式官网未列（媒体称后扭力梁△未证实）", "电耗9.9–11.7区间（吉尼斯口径8.571另说）△"],
    trims=[
        dict(name="550 智享", slug="aion-rt-550zhixiang", p0=9.98, price_note="官网指导价（2026-08焕新上市）", gate="⚠️",
             o=dict(bwh=56.6, rng=550, kwh=9.9)),
        dict(name="710 智尊（激光雷达）", slug="aion-rt-710zhizun-laser", p0=12.38, price_note="官网指导价", gate="✅",
             adas="laser_city", o=dict(bwh=70.1, rng=710, motor_kw=165, kwh=11.7),
             hw_adas=dict(noa="city", lidar=1, chip="速腾聚创M1+Orin-X 254TOPS", ev="A"),
             note="城区/高速领航+记忆泊车；605智豪10.98/605智享10.18同链条"),
    ],
    note="全系宁德时代；全系6kW V2L、热泵、双层流、主副驾通风加热、2.3米侧气帘+碰撞断高压；super版99秒巧克力换电（BaaS 8.88）；风阻0.208Cd；电耗实测达成率约95%",
)
SERIES["q05-2027"] = dict(
    site_series="q05", gen="2027款", energy="纯电", band="10万以下", ev="B",
    common=dict(volts=400, charge_min=None, integration=None, motor_kw=None, rwd=0, zero100=None,
                supplier="ningde", chem="LFP金钟罩2.0", susp=None, damp=None, wheel=None,
                kwh=None, winter=None, v2l=None, wb=None, frunk=0, trunk=None,
                bed="无纯平验证", seats=5, bags=None, chip=None, scr=None, spk=None,
                comfort=None, atmo=0, f4=3.5,
                adas="acc_nobsp", hw_adas=dict(noa=None, lidar=0, chip=None, ev="B")),
    sources=["合并清单懂车源口径", "shared《启源Q05三版本配置阶梯对比报告》《Q05版本配置与导购要点清单》（存量转录）"],
    conf=["2027款官网参数页复核待做（电控档位/气囊数）△", "逐款价格按区间端点落分△"],
    trims=[
        dict(name="506 入门", slug="q05-2027-entry", p0=8.99, price_note="区间下限△（51.9kWh宁德铁锂）", gate="⚠️", o=dict(bwh=51.9, rng=506)),
        dict(name="506 顶配", slug="q05-2027-top", p0=10.19, price_note="区间上限△", gate="⚠️", o=dict(bwh=51.9, rng=506), band="10-15万"),
    ],
    note="3C快充；金钟罩电池2.0；存量底稿可全量转录（本轮复用）",
)
SERIES["xingguang730-2026"] = dict(
    site_series="xingguang730", gen="EV 2026款", energy="纯电", band="10-15万", ev="A",
    common=dict(volts=400, charge_min=20, integration=None, motor_kw=100, rwd=0, zero100=None,
                supplier="unknown", chem="LFP神炼", susp="麦弗逊+多连杆", damp=None, wheel="215/55 R17铝圈",
                kwh=13.6, winter=60.4, v2l=None, wb=2910, frunk=0, trunk=540,
                bed="放倒1202L", seats=7, bags=None, chip=None, scr=None, spk=None,
                comfort=None, atmo=0, f4=3.5,
                adas="acc_nobsp", hw_adas=dict(noa="none", lidar=0, chip=None, ev="B")),
    sources=["新浪FAQ 2026-11-24", "汽车之家参数", "五菱官方", "媒体实测汇总"],
    conf=["侧滑门单侧电动（汽车之家口径）vs 双侧电动（2026款尊享另说）△——按汽车之家参数页终裁", "气囊数未查得△"],
    trims=[
        dict(name="500km 尊享型", slug="xingguang730-500zunxiang", p0=11.78, price_note="2026款指导价（经销商最低11.38）", gate="✅", o=dict(bwh=60, rng=500)),
        dict(name="500km 豪华型（2025款）", slug="xingguang730-500haohua", p0=10.98, price_note="2025款指导价", gate="✅", o=dict(bwh=60, rng=500)),
    ],
    note="12万内唯一500km级纯电7座MPV；2C快充15min补200km；上市49天破2万台、连续两月15万内MPV销冠；冬季高速达成约60.4%",
)
SERIES["alfa-t7-2026"] = dict(
    site_series="alfa-t7", gen="", energy="纯电", band="10-15万", ev="B",
    common=dict(volts=800, charge_min=15, integration=None, motor_kw=230, rwd=1, zero100=None,
                supplier="ningde", chem="三元（715版84.8kWh）", susp="麦弗逊+多连杆（麦格纳调校）", damp="CDC（MAX及以上）", wheel=None,
                kwh=None, winter=75, v2l=None, wb=3040, frunk=200, trunk=645,
                bed="放倒1845L", seats=5, bags=None, chip="MTK 8676", scr="1.1米天际屏+17.3英寸3K", spk=21,
                comfort=None, atmo=8.2, f4=3.5,
                adas="ads5_pro", hw_adas=dict(noa="city", lidar=1, chip="华为ADS 5 Pro+Limera舱内激光+27感知件", ev="A")),
    sources=["易车2026-11-23", "头条2026-11-01", "太平洋落地稿", "新浪试驾2026-11"],
    conf=["CDC档位上限待核△", "715版84.8kWh出自交付稿△", "230kW级后驱信源未逐款列△", "MAX/ULTRA非乾崑版=北汽元境+1激光（非ADS）△"],
    trims=[
        dict(name="650 PLUS", slug="alfa-t7-650plus", p0=13.68, price_note="指导价（补贴价13.58）", gate="⚠️",
             adas="no_l2", o=dict(rng=650, chem="LFP", damp=None, chip=None, spk=None, comfort=None),
             note="⚠️ 官网标注无智能辅助驾驶系统（入门）"),
        dict(name="715 MAX", slug="alfa-t7-715max", p0=14.98, price_note="指导价", gate="✅",
             adas="laser_city", o=dict(rng=715, bwh=84.8),
             hw_adas=dict(noa="hwy", lidar=1, chip="北汽元境+1车顶激光雷达", ev="B")),
        dict(name="715 ULTRA 乾崑版", slug="alfa-t7-715ultra-qiankun", p0=17.28, price_note="指导价", band="15-20万", gate="✅",
             o=dict(rng=715, bwh=84.8), note="ADS 5 Pro；8.2L冷暖箱+零重力座椅（高配）"),
    ],
    note="中大型纯电SUV第3（10月交付8131辆）；高速实测100-110km/h达成73-78%；得房率88.8%",
)
SERIES["betas3-2026"] = dict(
    site_series="betas3", gen="αS3", energy="纯电", band="10-15万", ev="A",
    common=dict(volts=400, charge_min=28, integration=None, motor_kw=159, rwd=0, zero100=7.1,
                supplier="ningde", chem="LFP巧克力换电", susp="麦弗逊+扭力梁（换电版口径）", damp="CBC稳适底盘", wheel=None,
                kwh=12, winter=None, v2l=3.3, wb=2876, frunk=0, trunk=465,
                bed="前排180°放平1.8m床", seats=5, bags=6, chip="8155", scr="15.6英寸2K+8.8仪表", spk=12,
                comfort="heat_vent", atmo=0, f4=3.5,
                adas="laser_city", hw_adas=dict(noa="city", lidar=1, chip="卓驭：192线激光+地平线J6M+高悟性大模型4.1", ev="A")),
    sources=["新浪2026-11-27", "易车2026-11", "北汽集团官网2026-11-13", "新浪FAQ"],
    conf=["换电版扭力梁/充电版悬架口径未分列△", "充电版最高660km对应电池容量未细列△"],
    trims=[
        dict(name="535 ULTRA 激光换电版", slug="betas3-535ultra-laser", p0=12.53, price_note="整车买断指导（租电8.53/限时7.88；买断限时10.88）", gate="✅",
             o=dict(bwh=54, rng=535), note="2026-11-13增推；99秒换电（实测94s）；月租399/599元"),
        dict(name="560 MAX 充电版", slug="betas3-560max", p0=9.28, price_note="懂车源口径△（充电版区间8.48–16.28）", gate="⚠️",
             adas="acc_nobsp", o=dict(rng=560),
             hw_adas=dict(noa="none", lidar=0, chip=None, ev="B"), note="450km版仅L2+循迹倒车"),
    ],
    note="连续4个月10万级纯电轿车销冠、7成用户选换电；床车口径佳；50W无线充+8点按摩",
)
SERIES["nano01-2026"] = dict(
    site_series="nano01", gen="2026款", energy="纯电", band="10万以下", ev="B",
    common=dict(volts=400, charge_min=30, integration="马赫E电驱（效率96%）", motor_kw=70, rwd=0, zero100=None,
                supplier="unknown", chem="LFP", susp=None, damp=None, wheel=None,
                kwh=None, winter=None, v2l=3.3, wb=2663, frunk=0, trunk=None,
                bed="无纯平验证", seats=5, bags=None, chip="8155（智趣版）", scr="12.8/15.6英寸2.5K", spk=None,
                comfort="heat_vent", atmo=0, f4=3.5,
                adas="acc_nobsp", hw_adas=dict(noa="none", lidar=0, chip=None, ev="B")),
    sources=["易车经销商页2026-11-13/11-22", "browse.cc 2026-10", "ZOL 2026-11-22"],
    conf=["悬架形式未公布△", "气囊数未查得△", "初心款无高级辅助（仅倒车影像+胎压）"],
    trims=[
        dict(name="330 智趣版", slug="nano01-330zhiqu", p0=5.98, price_note="指导价（2026-10-16上市，限时5.88起；终端-0.3~-1.0万）", gate="⚠️",
             adas="no_l2", o=dict(bwh=31.45, rng=330),
             note="8155下放+540°影像；无ACC"),
        dict(name="430 Ultra", slug="nano01-430ultra", p0=8.88, price_note="限时焕新价（指导9.28）", gate="⚠️",
             o=dict(bwh=42.3, rng=430), note="自动泊车+遥控泊车+全景影像；挚爱款高配50W无线充"),
    ],
    note="量子架构3号；无边框车门+隐藏门把手；FCW+AEB标配",
)
SERIES["idera5x-2026"] = dict(
    site_series="idera5x", gen="", energy="纯电", band="10-15万", ev="A",
    common=dict(volts=400, charge_min=None, integration=None, motor_kw=None, rwd=0, zero100=None,
                supplier="mix", chem="LFP（Max宁德）", susp="麦弗逊+多摆臂", damp=None, wheel=None,
                kwh=12.5, winter=None, v2l=3.5, wb=2815, frunk=0, trunk=394,
                bed="放倒1815L+158L下沉", seats=5, bags=7, chip="MTK 8676", scr="15.6英寸2.5K", spk=None,
                comfort=None, atmo=0, f4=3.5,
                adas="no_l2", hw_adas=dict(noa=None, lidar=0, chip=None, ev="B")),
    sources=["新华网2026-11-19", "央广网2026-11-16", "腾讯2026-11-12", "中国汽车新闻网"],
    conf=["充电倍率未公布细项△", "逐款价格按区间端点落分△（建议零售11.99–15.99，权益至2026-12-31）"],
    trims=[
        dict(name="Pro 415", slug="idera5x-pro-415", p0=11.99, price_note="建议零售（限时9.99）", gate="⚠️",
             o=dict(bwh=45.8, rng=415), note="APA/540°影像/哨兵；Max可9000元选装高阶包"),
        dict(name="Ultra 520 行云智驾", slug="idera5x-ultra-520", p0=15.99, price_note="建议零售（限时13.99）", band="15-20万", gate="✅",
             adas="laser_city", o=dict(bwh=58.5, rng=520, kwh=12.8, supplier="ningde"),
             hw_adas=dict(noa="city", lidar=1, chip="酷睿程征程6H 420TOPS+HS8端到端+192线激光", ev="A"),
             note="城区NOA/车位到车位/SVP记忆泊车；25.8英寸W-HUD+Face ID+DMS/OMS"),
    ],
    note="大众全球首款CMP+CEA车型；全系热泵3.5kW V2L、4nm 8676+豆包2.0、7气囊、83%高强钢；2年8折回购",
)
SERIES["id4crozz-2026"] = dict(
    site_series="id4crozz", gen="2026款", energy="纯电", band="10-15万", ev="B",
    common=dict(volts=400, charge_min=30, integration=None, motor_kw=125, rwd=1, zero100=None,
                supplier="unknown", chem=None, susp="麦弗逊+五连杆", damp=None, wheel=None,
                kwh=None, winter=None, v2l=None, wb=2765, frunk=0, trunk=512,
                bed="放倒约1540L", seats=5, bags=None, chip=None, scr="12.9英寸+5.3仪表", spk=7,
                comfort="heat_vent", atmo=0, f4=3.5,
                adas="acc_nobsp", hw_adas=dict(noa="none", lidar=0, chip=None, ev="B")),
    sources=["一汽-大众香港Wiki", "新浪FAQ 2026-11-20", "懂车帝原创2025-09-01"],
    conf=["⚠️ 电池类型两源冲突：磷酸铁锂（新浪FAQ）vs 三元锂（Wiki）——以官网为准△", "高配悬架软硬调节（DCC）档位待核△"],
    trims=[
        dict(name="纯享版 448", slug="id4crozz-448chunxiang", p0=14.99, price_note="指导价（终端12.89，-2.1万起）", gate="⚠️",
             o=dict(bwh=54.3, rng=448), note="IQ.Drive L2（ACC/车道保持/TSR）"),
        dict(name="暗黑骑士PRO 601", slug="id4crozz-601pro", p0=20.76, price_note="指导价", band="15-20万", gate="✅",
             o=dict(bwh=80.4, rng=601, motor_kw=170, comfort="front_rear"), note="Travel Assist 3.0+交互式变道+RPA/TPA；20英寸轮圈+12向座椅"),
    ],
    note="MEB后驱50:50；PURE+增ID.light/电动尾门/方向盘加热（18.59）",
)
SERIES["icv23-2027"] = dict(
    site_series="icar-v23", gen="超级V23 2027款", energy="纯电", band="10-15万", ev="A",
    common=dict(volts=400, charge_min=30, integration=None, motor_kw=100, rwd=1, zero100=None,
                supplier="unknown", chem="LFP", susp="麦弗逊+五连杆", damp=None, wheel=None,
                kwh=None, winter=None, v2l=6, wb=2735, frunk=0, trunk=None,
                bed="无纯平验证", seats=5, bags=None, chip="8155", scr="15.4英寸2.5K+8.88仪表", spk=None,
                comfort=None, atmo=0, f4=3.5,
                adas="hwy_noa", hw_adas=dict(noa="hwy", lidar=0, chip="猎鹰500：地平线J6E+22传感器", ev="A")),
    sources=["易车2026-11-19", "腾讯2026-11-19", "ZOL 2026-11-25", "汽车之家口碑稿2026-11-16"],
    conf=["电池供应商未标注△", "气囊数未查得△", "401版快充0.5h / 550/501版0.33h（提速）分档△"],
    trims=[
        dict(name="401 两驱进阶", slug="icar-v23-401jinjie", p0=10.98, price_note="指导价（2026-11-16到店，终端-1万=9.98）", gate="⚠️",
             adas="acc_nobsp", o=dict(bwh=59.53, rng=401, charge_min=30), note="基础智驾"),
        dict(name="550 两驱超级运动", slug="icar-v23-550yundong", p0=13.88, price_note="指导价", gate="✅",
             o=dict(bwh=80.16, rng=550, motor_kw=185, charge_min=20), note="猎鹰500标配：高速NOA+自动泊车"),
        dict(name="501 四驱巅峰", slug="icar-v23-501dianfeng", p0=15.48, price_note="指导价", band="15-20万", gate="✅",
             o=dict(bwh=80.16, rng=501, motor_kw=335, rwd=0, zero100=4.5, charge_min=20), note="335kW四驱4.5s"),
    ],
    note="4220×1915×1845mm方盒子；热泵+6kW V2L；29处改装点位；整车+三电终身质保（首任）；无800V",
)

# ════════════════ 15万以上批（搜索员B底稿） ════════════════

SERIES["lingke10-2026"] = dict(
    site_series="lingke10", gen="", energy="纯电", band="15-20万", ev="A",
    common=dict(volts=900, charge_min=6, integration=None, motor_kw=300, rwd=1, zero100=5.9,
                supplier="unknown", chem="LFP神盾金砖", susp="双叉臂+多连杆（全铝合金）", damp="CCD+智能魔毯（高配）", wheel="19寸铝圈（21寸可选）",
                kwh=None, winter=None, v2l=None, wb=3005, frunk=66, trunk=567,
                bed="无纯平验证", seats=5, bags=None, chip="8295", scr="12.7仪表+15.4中控（Ultra 25.6 AR-HUD）", spk=23,
                comfort="full_front", atmo=5.7, f4=3.5, cd=None,
                adas="h5_full", hw_adas=dict(noa="city", lidar=1, chip="千里浩瀚H5 Orin-Y 200TOPS（Ultra H7 Thor-U 700TOPS）", ev="A")),
    sources=["领克官网 cars/10ev+10-configurator 2026-12", "中国经济网 cet.com.cn 2026-09/11"],
    conf=["气囊数未披露△", "77kWh版800V（非900V）——按版本覆写", "电耗/V2L未披露△"],
    trims=[
        dict(name="701 Max", slug="lingke10-701max", p0=18.39, price_note="指导价（11月限时16.99起）", gate="✅",
             o=dict(bwh=77, rng=701, volts=800), note="77kWh版10-80%至快10.5min"),
        dict(name="816 Ultra", slug="lingke10-816ultra", p0=20.59, price_note="指导价", gate="✅",
             adas="h7", o=dict(bwh=95, rng=816, motor_kw=370, zero100=5.2, damp="CCD+魔毯"),
             hw_adas=dict(noa="city", lidar=1, chip="Thor-U 700TOPS+激光", ev="A"), note="95kWh 10-80% 5.5min（V4桩1.32MW）"),
    ],
    note="SEA浩瀚900V；主动升降尾翼（>70km/h）；5.7L冷热冰箱；扭转刚度45500；701Ultra 18.99同链条",
)
SERIES["lingke10plus-2026"] = dict(
    site_series="lingke10plus", gen="10+", energy="纯电", band="20万+", ev="A",
    common=dict(volts=900, charge_min=None, integration=None, motor_kw=680, rwd=0, zero100=3.2,
                supplier="unknown", chem="LFP神盾金砖", susp="双叉臂+多连杆（全铝合金）", damp="CCD+魔毯", wheel="21寸锻造",
                kwh=None, winter=None, v2l=None, wb=3005, frunk=66, trunk=567,
                bed="无纯平验证", seats=5, bags=None, chip="8295", scr="12.7仪表+15.4中控", spk=23,
                comfort="full_front", atmo=5.7, f4=3.5,
                adas="h7", hw_adas=dict(noa="city", lidar=1, chip="Thor-U 700TOPS+激光", ev="A")),
    sources=["领克官网2026-12", "中国经济网2026-09/11"],
    conf=["电耗/气囊/储物未披露△"],
    trims=[
        dict(name="四驱运动版", slug="lingke10plus-sport", p0=23.39, price_note="指导价（限时21.99）", gate="✅", o=dict(bwh=77, rng=536)),
        dict(name="竞速版", slug="lingke10plus-jingsu", p0=24.99, price_note="指导价（限时23.59）", gate="✅",
             o=dict(bwh=77, rng=536), note="两段可调碳纤维尾翼（109.1kg下压力）+赛道桶椅；100-0刹停33.31m"),
    ],
    note="680kW/925Ps/913N·m四驱；Brembo打孔盘+赛用刹车片",
)
SERIES["m8ev-2026"] = dict(
    site_series="m8ev", gen="新M8纯电", energy="纯电", band="20万+", ev="A",
    common=dict(volts=800, charge_min=15, integration=None, motor_kw=227, rwd=1, zero100=None,
                supplier="ningde", chem="三元巨鲸3.0", susp="双叉臂+五连杆", damp="双腔闭式空悬+双阀CDC全系", wheel="20寸铝圈（21寸可选）",
                kwh=None, winter=None, v2l=None, wb=3105, frunk=210, trunk=None,
                bed="无纯平验证", seats=5, bags=None, chip=None, scr="17.2英寸3.4K三联屏+21英寸4K后排吸顶", spk=25,
                comfort="zero_g_full", atmo=-18, f4=3.5, cd=0.254,
                adas="ads5_pro", hw_adas=dict(noa="city", lidar=1, chip="ADS5+WEWA2.0：896线主激光+3固态共38传感器（L3架构）", ev="A")),
    sources=["易车实测2026-11-15", "太平洋汽车2026-11-13", "易车购车手册2026-11"],
    conf=["续航两说：800km（120kWh）vs 830km△", "气囊数/加速/制动未披露△", "座舱芯片未披露△"],
    trims=[
        dict(name="Max+ 五座（100kWh）", slug="m8ev-max5", p0=39.98, price_note="指导价（2026-11-13上市；首销权益至2027-01-03至高3.5万）", gate="✅",
             o=dict(bwh=100, rng=708), note="后驱227kW；±8°后轮转向Max+选装"),
        dict(name="Ultra 六座（120kWh）", slug="m8ev-ultra6", p0=46.98, price_note="指导价", gate="✅",
             o=dict(bwh=120, rng=800, motor_kw=387, rwd=0, seats=6), note="四驱387kW；±8°后轮转向Ultra标配（转弯半径4.98m）"),
    ],
    note="华为途灵平台+玄武车身；前备厢210L；160处隔音；-18℃超低温冷暖箱；增程版同价不计入",
)
SERIES["ix3-2026"] = dict(
    site_series="ix3", gen="新世代", energy="纯电", band="20万+", ev="A",
    common=dict(volts=800, charge_min=22, integration="第六代eDrive", motor_kw=195, rwd=1, zero100=6.8,
                supplier="ningde", chem="LFP（30L麒麟系）", susp=None, damp=None, wheel="20寸M气动（21寸可选）",
                kwh=None, winter=None, v2l=None, wb=3005, frunk=None, trunk=None,
                bed="放倒1900L", seats=5, bags=8, chip=None, scr="17.9英寸向心中控+视平线全景显示+3D HUD", spk=16,
                comfort="heat_vent", atmo=0, f4=3.5,
                adas="vision_hwy", hw_adas=dict(noa="city", lidar=0, chip="纯视觉7摄+5毫米波+12超声波，SA8650，Momenta R7世界模型", ev="A")),
    sources=["中国质量新闻网2026-11-28", "汽车之家2026-11", "腾讯新闻2026-11-25"],
    conf=["空悬配置缺△", "V2L/电耗/冬测缺△", "气囊为豪华车常规配置推定（最多11口径缺）△"],
    trims=[
        dict(name="30L", slug="ix3-30l", p0=26.99, price_note="全国统一价（2026-11-25上市并交付）", gate="✅",
             o=dict(bwh=77, rng=630), note="后驱195kW励磁同步；3D HUD选装"),
        dict(name="50L xDrive", slug="ix3-50l", p0=33.99, price_note="全国统一价", gate="✅",
             o=dict(bwh=113.4, rng=919, motor_kw=345, rwd=0, chem="三元大圆柱46mm", zero100=4.9),
             note="345kW四驱；3D HUD标配；10-80%约21-22min"),
    ],
    note="Neue Klasse+Heart of Joy驾控超脑；阿里大模型+DeepSeek；Harman Kardon全系；40L xDrive 29.99（86.9kWh三元，702km）同链条；城区领航7年延长服务",
)
SERIES["xp7-2026"] = dict(
    site_series="xp7", gen="2026款", energy="纯电", band="20万+", ev="A",
    common=dict(volts=800, charge_min=12, integration="中置电驱MR/MAWD", motor_kw=270, rwd=1, zero100=5.28,
                supplier="unknown", chem="LFP", susp="虚拟主销双叉臂+五连杆", damp="双腔空悬+智能可变阻尼全系", wheel="20寸铝圈（21寸锻造可选）",
                kwh=12, winter=None, v2l=None, wb=3008, frunk=56, trunk=575,
                bed="放倒1929L", seats=5, bags=None, chip="8295P", scr="15.6英寸三轴灵动屏+8.8仪表+8英寸后排+87英寸AR-HUD", spk=23,
                comfort="full_front", atmo=3, f4=3.5, cd=0.201,
                adas="xngp", hw_adas=dict(noa="city", lidar=0, chip="图灵AI芯片750TOPS（Ultra可选双芯1500/三芯2250）", ev="A")),
    sources=["小鹏官网 p7n/configuration.html 2026-12", "中国质量新闻网2026-11-28"],
    conf=["气囊数/V2L/冬测缺△", "820版三元/铁锂分档按官网口径（702/820铁锂、750三元）"],
    trims=[
        dict(name="702 Max", slug="xp7-702max", p0=20.38, price_note="指导价", band="20万+", gate="✅", o=dict(rng=702)),
        dict(name="750 四驱鹏翼 Ultra", slug="xp7-750ultra", p0=30.18, price_note="指导价", gate="✅",
             o=dict(rng=750, bwh=None, chem="三元", motor_kw=437, rwd=0, zero100=3.7, kwh=13.5),
             note="437kW/695N·m四驱3.7s；鹏翼门；图灵NGP+第二代VLA满血"),
    ],
    note="全域800V SiC 5C（10min补能525km）；Brembo四活塞33.16m；23扬声器7.1.4全系；820 Max 22.38同链条；50:50前后配重",
)
SERIES["g7-2026"] = dict(
    site_series="g7", gen="2026款", energy="纯电", band="20万+", ev="B",
    common=dict(volts=800, charge_min=None, integration=None, motor_kw=218, rwd=1, zero100=6.5,
                supplier="unknown", chem=None, susp=None, damp=None, wheel=None,
                kwh=None, winter=None, v2l=None, wb=2890, frunk=0, trunk=None,
                bed="无纯平验证", seats=5, bags=None, chip=None, scr=None, spk=None,
                comfort="full_front", atmo=0, f4=3.5,
                adas="xngp", hw_adas=dict(noa="city", lidar=0, chip="3颗图灵AI芯片2250TOPS+本地大模型", ev="B")),
    sources=["中关村在线2026-11-25", "太平洋汽车2026-12-03", "易车对比文2026-11"],
    conf="参数密度低：电池供应商/悬架/气囊/储物/扬声器等【缺】——官网补采待办（二轮）".split("；"),
    trims=[
        dict(name="纯电 602 Max", slug="g7-602max", p0=19.58, price_note="指导价", band="15-20万", gate="⚠️", o=dict(rng=602)),
        dict(name="纯电 702 Max", slug="g7-702max", p0=20.58, price_note="指导价", gate="⚠️", o=dict(rng=702)),
    ],
    note="中型AI后驱SUV，得房率88%；800V SiC 5C（10min补436km）；增程1704版本不计入",
)
SERIES["zeekr001-2026"] = dict(
    site_series="zeekr-001", gen="焕新版", energy="纯电", band="20万+", ev="A",
    common=dict(volts=900, charge_min=7, integration=None, motor_kw=370, rwd=1, zero100=4.98,
                supplier="unknown", chem="LFP神盾金砖", susp="CCD电磁减振+闭式双腔空悬+智能魔毯", damp="CCD+魔毯", wheel=None,
                kwh=13.6, winter=None, v2l=6, wb=3005, frunk=0, trunk=740,
                bed="放倒2144L", seats=5, bags=9, chip="8295", scr="16英寸3.5K Mini LED旋转+39.3英寸AR-HUD+13.02仪表+8英寸后排", spk=29,
                comfort="front_rear", atmo=6.8, f4=3.5, cd=0.23,
                adas="h7", hw_adas=dict(noa="city", lidar=1, chip="千里浩瀚H7 Thor-U 700TOPS+激光+31感知", ev="A")),
    sources=["极氪官网 zeekrlife.com 2026-12", "百度百科2026-12", "头条评测2026-11"],
    conf=["逐款价格按区间端点落分△（26.98–32.98，权益25.98–31.98）", "轮毂规格未细列△", "官方确认2026无换代、2027 Q1推2027款"],
    trims=[
        dict(name="后驱 710（95kWh金砖）", slug="zeekr001-710rwd", p0=26.98, price_note="区间下限△", gate="✅",
             o=dict(bwh=95, rng=710, kwh=13.6), note="12C 10-80%最快7min（V4桩1.32MW）"),
        dict(name="四驱 810（103kWh麒麟）", slug="zeekr001-810awd", p0=32.98, price_note="区间上限△", gate="✅",
             o=dict(bwh=103, rng=810, motor_kw=680, rwd=0, zero100=2.83, chem="三元麒麟", kwh=14.6, supplier="ningde"),
             note="680kW/925Ps 2.83s极速280；Brembo六活塞（纪念版）"),
    ],
    note="全栈900V（924V峰值）SEA；29扬声器4680W ZEEKR Sound Max；伊姆斯躺椅+3D按摩20点位+6.8L冰箱+星空顶；五周年版KW绞牙",
)
SERIES["zeekr7x-2027"] = dict(
    site_series="zeekr-7x", gen="2027款", energy="纯电", band="20万+", ev="B",
    common=dict(volts=900, charge_min=11, integration=None, motor_kw=370, rwd=1, zero100=None,
                supplier="unknown", chem="LFP金砖", susp="双叉臂+五连杆", damp="CCD电磁减振+空悬", wheel=None,
                kwh=None, winter=None, v2l=None, wb=None, frunk=0, trunk=None,
                bed="无纯平验证", seats=5, bags=None, chip=None, scr=None, spk=None,
                comfort="zero_g_full", atmo=0, f4=3.5,
                adas="h7", hw_adas=dict(noa="city", lidar=1, chip="千里浩瀚G-ASD 4.1+31感知", ev="A")),
    sources=["央视网2026-12-01", "新华网2026-11-28"],
    conf="参数密度低：扬声器/气囊数/储物/轮毂/续航全版本【缺】——官网补采待办".split("；"),
    trims=[
        dict(name="后驱 Max（85kWh）", slug="zeekr7x-max-85", p0=22.98, price_note="指导价（2026-11-27广州车展上市；限时21.68起）", gate="✅",
             o=dict(bwh=85, rng=680), note="新增85kWh神盾金砖5.5C（10-80%最快10.5min）"),
        dict(name="四驱 Ultra（103kWh麒麟）", slug="zeekr7x-ultra-103", p0=26.98, price_note="指导价", gate="✅",
             o=dict(bwh=103, rng=None, motor_kw=585, rwd=0, zero100=2.98, chem="三元麒麟", supplier="ningde"), note="585kW 2.98s；离地最高230mm"),
    ],
    note="全系900V；空间利用率83.34%；第四代纤晶车身+金箍棒穹甲（10处2000MPa）；三五星认证；RNC主动降噪全系；Max+ 23.98同链条",
)
SERIES["bozhi7-2026"] = dict(
    site_series="bozhi7", gen="", energy="纯电", band="15-20万", ev="A",
    common=dict(volts=400, charge_min=24, integration="华为智擎电驱", motor_kw=207, rwd=1, zero100=None,
                supplier="unknown", chem="LFP", susp="双叉臂+多连杆", damp="双腔空悬+SDC+预瞄（Max/Ultra）", wheel="20寸铝圈（21寸可选）",
                kwh=None, winter=None, v2l=3.3, wb=3020, frunk=0, trunk=None,
                bed="无纯平验证", seats=5, bags=10, chip=None, scr="15.6英寸2K+8.8仪表（Ultra 27英寸HUD）", spk=23,
                comfort="front_rear", atmo=None, f4=3.5,
                adas="momenta", hw_adas=dict(noa="city", lidar=1, chip="Momenta R6+1激光+27传感器（终身免费OTA）", ev="A")),
    sources=["广汽丰田官网 gac-toyota.com.cn 2026-12", "车讯网2026-12-09", "易车2026-11-15", "百度百科"],
    conf=["限时权益15.48起△（经销商限时14.78–19.98）", "电耗/风阻缺△", "空悬为Max/Ultra或选装——入门版按无空悬落分"],
    trims=[
        dict(name="600 Pro", slug="bozhi7-600pro", p0=16.98, price_note="指导价（2026-03-29上市）", gate="✅",
             adas="acc_nobsp", o=dict(bwh=71.35, rng=600, damp=None, spk=None, comfort=None,
             hw_adas=dict(noa="none", lidar=0, chip=None, ev="B")), note="Toyota Pilot L2（非激光版）"),
        dict(name="710 Ultra 激光雷达", slug="bozhi7-710ultra-laser", p0=22.98, price_note="指导价", band="20万+", gate="✅",
             o=dict(bwh=88.13, rng=710), note="副驾双电机零重力+雅马哈23扬声器2360W；自燃/智驾泊车/电池衰减三担责"),
    ],
    note="D级尺寸（5130×1965，轴距3020mm）；鸿蒙座舱5+MoLA；高强钢+铝合金73%；全系热泵；30-80%≤24min",
)
SERIES["q6letron-2026"] = dict(
    site_series="q6letron", gen="", energy="纯电", band="20万+", ev="A",
    common=dict(volts=800, charge_min=20, integration=None, motor_kw=205, rwd=1, zero100=6.3,
                supplier="ningde", chem="LFP（长续航）/三元（107kWh）", susp="五连杆+五连杆", damp="自适应空悬（可选）", wheel=None,
                kwh=None, winter=None, v2l=None, wb=2995, frunk=0, trunk=526,
                bed="无纯平验证", seats=5, bags=None, chip=None, scr="11.9仪表+14.5 OLED中控+10.9副驾+88英寸AR-HUD", spk=None,
                comfort=None, atmo=0, f4=3.5,
                adas="ads5_pro", hw_adas=dict(noa="city", lidar=1, chip="华为乾崑深度定制：2激光+5毫米波+12超声波+13摄像头", ev="A")),
    sources=["奥迪官网 audi.cn 2026-04-10", "百度百科 Q6L e-tron"],
    conf=["气囊数/V2L/电耗缺△", "Sportback三档28.98–41.98同链条单列待办"],
    trims=[
        dict(name="长续航版（95kWh）", slug="q6letron-longrange", p0=27.98, price_note="指导价（限时26.98）", gate="✅",
             o=dict(bwh=95, rng=715), note="2026-04-10焕新上市"),
        dict(name="quattro 乾崑智驾版（107kWh）", slug="q6letron-quattro", p0=39.98, price_note="指导价", gate="✅",
             o=dict(bwh=107, rng=668, motor_kw=405, rwd=0, zero100=4.5, chem="三元"),
             note="405kW双电机4.5s；Brembo；超长续航乾崑版33.98（709km）同链条"),
    ],
    note="PPE平台（与保时捷联合）E³1.2；800V 270kW（10min补294km）；无图城市NOA；电池区超高强钢近100%（2150MPa）",
)
SERIES["a6letron-2026"] = dict(
    site_series="a6letron", gen="", energy="纯电", band="20万+", ev="B",
    common=dict(volts=800, charge_min=None, integration=None, motor_kw=265, rwd=1, zero100=5.7,
                supplier="ningde", chem="LFP（长续航）/三元", susp="五连杆+五连杆", damp="自适应空悬（高配）", wheel=None,
                kwh=None, winter=None, v2l=None, wb=3076, frunk=0, trunk=None,
                bed="无纯平验证", seats=5, bags=9, chip=None, scr=None, spk=None,
                comfort=None, atmo=0, f4=3.5, cd=0.22,
                adas="ads5_pro", hw_adas=dict(noa="city", lidar=1, chip="华为乾崑：嵌入式双激光（196°视野）+13摄+5毫米波+12超声波=32硬件", ev="A")),
    sources=["奥迪官网2026-04-10", "头条2026-11-27", "新京报2026-11"],
    conf=["续航两说：815km vs 后驱770km△", "储物/扬声器数/V2L/冬测缺△"],
    trims=[
        dict(name="长续航版（95kWh）", slug="a6letron-longrange", p0=30.98, price_note="指导价（2026-04-10上市）", gate="✅", o=dict(bwh=95, rng=720)),
        dict(name="quattro 乾崑版（107kWh）", slug="a6letron-quattro", p0=43.98, price_note="指导价", gate="✅",
             o=dict(bwh=107, rng=815, motor_kw=405, rwd=0, zero100=4.5),
             note="首发乾崑36.98/超长续航34.98同链条；宝华韦健（试驾口径）；扭转刚度36500"),
    ],
    note="C级豪华纯电轿车（PPE首款轿车）；风阻0.22（奥迪国产最低）；热成型钢36.1%、铝+高强钢84.8%；涉水500mm；最高9气囊",
)
SERIES["z9s-2026"] = dict(
    site_series="z9s", gen="纯电版", energy="纯电", band="20万+", ev="A",
    common=dict(volts=800, charge_min=None, integration=None, motor_kw=370, rwd=1, zero100=None,
                supplier="unknown", chem="LFP二代刀片", susp="云辇-A空悬+路面预瞄2.0全系", damp="云辇-A+预瞄", wheel=None,
                kwh=None, winter=None, v2l=None, wb=3025, frunk=120, trunk=470,
                bed="无纯平验证", seats=5, bags=9, chip=None, scr="17.3英寸中控（15.6另说△）", spk=18,
                comfort="zero_g_full", atmo=7, f4=3.5, cd=0.22,
                adas="tsb_laser", hw_adas=dict(noa="city", lidar=1, chip="天神之眼5.0大模型+车顶激光", ev="A")),
    sources=["腾势官网 tengshiauto.com.cn 2026-09-23", "新浪/青岛新闻网2026-09"],
    conf=["轮毂/电耗/冬测缺△", "1000V平台按800V满分口径（v3.4条款）", "中控屏17.3 vs 15.6两说△"],
    trims=[
        dict(name="闪充尊荣型", slug="z9s-zunrong", p0=25.58, price_note="指导价（2026-09-23上市）", gate="✅",
             o=dict(rng=780), note="1000V闪充：10-70%最快5min；-30℃下20-97%约12min"),
        dict(name="易三方性能型", slug="z9s-yisanfang", p0=32.58, price_note="指导价", gate="✅",
             o=dict(bwh=122.5, rng=1100, motor_kw=890, rwd=0, zero100=2.68), note="890kW/1210PS 2.68s；双向10°后轮转向（半径4.75m）；1100km全球量产纪录"),
    ],
    note="准D级轿跑（5090×1980）；帝瓦雷18扬；7L冷暖冰箱；前排双零重力NASA标准；AEB 150km/h；钢铝91.1%；电芯终身质保",
)
SERIES["ls8neo-2026"] = dict(
    site_series="ls8neo", gen="LS8 NEO 纯电", energy="纯电", band="20万+", ev="B",
    common=dict(volts=800, charge_min=None, integration=None, motor_kw=300, rwd=1, zero100=None,
                supplier="ningde", chem=None, susp=None, damp="灵蜥全线控+双向24°后轮转向", wheel=None,
                kwh=None, winter=None, v2l=None, wb=3060, frunk=0, trunk=None,
                bed="无纯平验证", seats=5, bags=None, chip=None, scr="27.1英寸5K驾舱屏+15.6副驾+21.5后排吸顶", spk=None,
                comfort=None, atmo=0, f4=3.5,
                adas="momenta", hw_adas=dict(noa="city", lidar=1, chip="Thor+520线超视域激光+Momenta物理AI世界模型", ev="B")),
    sources=["第一电动2026-11"],
    conf="参数密度低：正式价/悬架细节/气囊/V2L【缺】——预售口径落分△".split("；"),
    trims=[
        dict(name="93kWh 版", slug="ls8neo-93", p0=24.98, price_note="预售权益价（2026-11-05；正式价待官宣）", gate="⚠️", o=dict(bwh=93, rng=684)),
        dict(name="103kWh 版", slug="ls8neo-103", p0=26.98, price_note="预售权益价", gate="⚠️", o=dict(bwh=103, rng=752)),
    ],
    note="5085×2000×1807mm；转弯半径4.85m；二排柯布西耶电动沙发椅",
)
SERIES["nx8-2026"] = dict(
    site_series="nx8", gen="纯电", energy="纯电", band="15-20万", ev="B",
    common=dict(volts=800, charge_min=None, integration=None, motor_kw=None, rwd=1, zero100=None,
                supplier="unknown", chem="LFP", susp="麦弗逊+五连杆", damp=None, wheel=None,
                kwh=None, winter=None, v2l=None, wb=2917, frunk=0, trunk=773,
                bed="无纯平验证", seats=5, bags=None, chip=None, scr=None, spk=None,
                comfort=None, atmo=0, f4=3.5,
                adas=None, hw_adas=dict(noa=None, lidar=0, chip=None, ev="B")),
    sources=["汽车之家优创2026"],
    conf="参数密度低：座舱/智驾/气囊/扬声器/动力参数【缺】——官网补采待办".split("；"),
    trims=[
        dict(name="650 Max", slug="nx8-650max", p0=18.49, price_note="指导价（2026-04-08上市）", gate="⚠️", o=dict(bwh=81, rng=650)),
    ],
    note="800V 5C超充；后置后驱；4870×1920×1680mm",
)
SERIES["glcev-2026"] = dict(
    site_series="glcev", gen="纯电GLC L", energy="纯电", band="20万+", ev="A",
    common=dict(volts=800, charge_min=22, integration=None, motor_kw=310, rwd=0, zero100=4.9,
                supplier="unknown", chem="三元高镍", susp=None, damp="AIRMATIC空悬+ADS+（S级同源）", wheel="235/50R20+265/45R20前后配",
                kwh=13.9, winter=None, v2l=None, wb=3027, frunk=128, trunk=570,
                bed="放倒1740L", seats=5, bags=11, chip="8295", scr="39.1英寸MBUX一体巨幕（10.3+14+14分体另说△）", spk=None,
                comfort="full_front", atmo=0, f4=3.5,
                adas="momenta", hw_adas=dict(noa="city", lidar=0, chip="Momenta R7世界模型（80亿公里数据）", ev="B")),
    sources=["央视网2026-11-29", "新浪汽车2026-11-27", "百度百科奔驰GLC纯电"],
    conf=["扬声器/V2L/冬测缺△", "座舱屏一体巨幕vs分体超级屏两说△", "智驾分档：晖银版高速NOA、星铂版城区NOA——入门按高速档落分"],
    trims=[
        dict(name="300 L 皓雅版", slug="glcev-300haoya", p0=26.99, price_note="指导价（2026-11-27新增，限时25.49）", gate="✅",
             adas="vision_hwy", o=dict(bwh=85.5, rng=680), note="双永磁电机四驱310kW/800N·m"),
        dict(name="400 L 星铂版", slug="glcev-400xingbo", p0=36.22, price_note="指导价", gate="✅",
             o=dict(bwh=85.5, rng=680), note="城区NOA+车位到车位；2+2+2六座独立二排；PDLC电控9分区天幕"),
    ],
    note="MB.EA首款国产；350L晖银29.99（2026-07-08上市）/鎏金33.98同链条；后轮双向4.5°主动转向（直径11.3m）；最多11气囊",
)
SERIES["es6-2026"] = dict(
    site_series="es6", gen="2026款", energy="纯电", band="20万+", ev="B",
    common=dict(volts=400, charge_min=36, integration=None, motor_kw=360, rwd=0, zero100=4.5,
                supplier="unknown", chem=None, susp=None, damp=None, wheel=None,
                kwh=None, winter=None, v2l=None, wb=None, frunk=0, trunk=None,
                bed="无纯平验证", seats=5, bags=None, chip=None, scr=None, spk=None,
                comfort=None, atmo=0, f4=3.5,
                adas="laser_city", hw_adas=dict(noa="city", lidar=1, chip="蔚来NWM世界模型+Aquila（细节缺）", ev="B")),
    sources=["新浪2026-12（引汽车之家/易车/懂车帝参数页）"],
    conf="悬架/座舱/气囊/智驾硬件细节【缺】——官网/懂车帝车型页补采待办；400V口径为快充0.6h推定△（蔚来换电体系）".split("；"),
    trims=[
        dict(name="100kWh 版", slug="es6-2026-100", p0=33.80, price_note="指导价（2026年4月；BaaS约23万+月租728元）", gate="✅", o=dict(bwh=100, rng=650)),
        dict(name="自然奇境版 630", slug="es6-2026-ziranqijing", p0=35.00, price_note="指导价", gate="✅", o=dict(rng=630)),
    ],
    note="中型纯电SUV 5座；双电机360kW/700N·m 4.5s极速200；三年或12万公里整车质保；懂车帝口碑4.05分（859人）；75kWh标准续航约510km",
)
SERIES["es8-2026"] = dict(
    site_series="es8", gen="第三代2026款", energy="纯电", band="20万+", ev="B",
    common=dict(volts=900, charge_min=None, integration=None, motor_kw=520, rwd=0, zero100=3.97,
                supplier="unknown", chem="三元+铁锂混合", susp="前双叉臂+后多连杆", damp="主动空悬+CDC", wheel=None,
                kwh=None, winter=None, v2l=None, wb=3130, frunk=230, trunk=547,
                bed="放倒1561L", seats=6, bags=9, chip="神玑NX9031", scr=None, spk=27,
                comfort="front_rear", atmo=0, f4=3.5,
                adas="laser_city", hw_adas=dict(noa="city", lidar=1, chip="Aquila 31感知+神玑NX9031+NWM世界模型", ev="B")),
    sources=["百度百科2026-12", "新浪2026-12-06", "蔚来官网2026-11-27"],
    conf=["轮毂/电耗/V2L缺△", "加速3.97s vs 五座运动3.9s两说△", "换电3min口径；BaaS立减约8万+"],
    trims=[
        dict(name="行政豪华 5座", slug="es8-2026-xz5", p0=38.28, price_note="指导价（第三代2025-09-20上市；大五座2026-07-09）", gate="✅", o=dict(bwh=102, rng=635, seats=5)),
        dict(name="签名版", slug="es8-2026-qianming", p0=42.28, price_note="指导价（玄金揽月特别版43.48/45.88另计）", gate="✅",
             o=dict(bwh=102, rng=655, seats=6)),
    ],
    note="大型纯电SUV 5/6/7座（5280×2010，轴距3130mm）；全域900V；40136N·m/°扭转刚度、89%铝+高强钢；100km/h三向连环碰撞首个；累计17万台",
)
SERIES["l80-2026"] = dict(
    site_series="l80", gen="", energy="纯电", band="20万+", ev="A",
    common=dict(volts=900, charge_min=25, integration=None, motor_kw=340, rwd=1, zero100=5.7,
                supplier="ningde", chem="三元", susp="双叉臂+五连杆", damp="单腔空悬+CDC（100mm行程）", wheel=None,
                kwh=14.3, winter=None, v2l=None, wb=3110, frunk=240, trunk=1200,
                bed="放倒2600L/纵深2200mm（床车口径佳）", seats=5, bags=None, chip="8295P级（Coconut+ 3.3.0）", scr="17.3英寸3K+8英寸场景屏（Max+起）", spk=23,
                comfort="front_rear", atmo=8.8, f4=3.5,
                adas="vision_hwy", hw_adas=dict(noa="city", lidar=1, chip="Pro版Orin-X纯视觉；Max+/Ultra+神玑NX9031+192线激光+4D毫米波共30感知", ev="B")),
    sources=["汽车之家车家号2026-11", "易车2026-11-23", "头条2026-12", "shared《乐道L80统一口径要点清单》"],
    conf=["轮毂/气囊数/风阻缺△", "900V平台10-80%约25min"],
    trims=[
        dict(name="Pro", slug="l80-pro", p0=24.28, price_note="指导价（BaaS立减8.6万=15.68；85kWh月租899元）", gate="✅",
             adas="vision_hwy", o=dict(rng=615), hw_adas=dict(noa="city", lidar=0, chip="Orin-X纯视觉", ev="B"),
             note="2026年5月上市；换电约3min（蔚来4200+站，高速1000+）"),
        dict(name="Ultra+", slug="l80-ultraplus", p0=27.98, price_note="指导价（BaaS 19.38）", gate="✅",
             o=dict(rng=570, motor_kw=440, rwd=0, zero100=4.5, kwh=15.4), note="四驱440kW 4.5s；神玑NX9031；Max+ 25.98同链条"),
    ],
    note="大五座（5145×1998，轴距3110mm）；全系空悬+电吸门；铝+高强钢84%+（38150N·m/°）；整备2250–2335kg；53处储物",
)
SERIES["v8ev-2026"] = dict(
    site_series="v8ev", gen="纯电版", energy="纯电", band="20万+", ev="A",
    common=dict(volts=800, charge_min=15, integration=None, motor_kw=None, rwd=1, zero100=None,
                supplier="unknown", chem="三元巨鲸", susp="双叉臂+多连杆", damp="双腔空簧+双阀CDC", wheel="19寸铝圈全系",
                kwh=None, winter=None, v2l=None, wb=3250, frunk=0, trunk=674,
                bed="放倒1552L", seats=6, bags=None, chip=None, scr="寰宇三联屏+26英寸WHUD", spk=25,
                comfort="zero_g_full", atmo=10.9, f4=3.5, cd=0.226,
                adas="ads5_pro", hw_adas=dict(noa="city", lidar=1, chip="乾崑ADS5：至多38传感器双激光方案，L3架构（120km/h L3跨城路测开启）", ev="A")),
    sources=["央广网2026-11-21", "央视5G 2026-11-21", "环球网2026-11-20"],
    conf=["气囊总数/电耗/V2L缺△", "动力参数逐款未列△", "价格口径：指导31.98–42.98（纯电Max 34.98起）vs 预售32.98△——按分款指导价落分"],
    trims=[
        dict(name="纯电 Max", slug="v8ev-max", p0=34.98, price_note="指导价（2026-11-20上市即交付）", gate="✅", o=dict(bwh=120, rng=830)),
        dict(name="纯电 Ultra+", slug="v8ev-ultraplus", p0=42.98, price_note="指导价", gate="✅", o=dict(bwh=120, rng=830)),
    ],
    note="家庭智慧旗舰MPV（增程+纯电双动力，仅采纯电）；5335×2005×1805mm轴距3250mm；全系4零重力座椅（二排45°/90°/180°旋转+150mm横移）；得房率69.3%；13横11纵玄武车身+2.2GPa门环；增程版不计入",
)
SERIES["taishan-2027"] = dict(
    site_series="taishan", gen="2027款纯电", energy="纯电", band="20万+", ev="A",
    common=dict(volts=800, charge_min=20, integration=None, motor_kw=475, rwd=0, zero100=5.5,
                supplier="ningde", chem="三元琥珀2.0", susp="双叉臂+五连杆", damp="三腔空悬+EDC魔毯", wheel="22寸（275/45R22）",
                kwh=None, winter=None, v2l=None, wb=3120, frunk=108, trunk=None,
                bed="无纯平验证", seats=6, bags=None, chip=None, scr="双15.6英寸2.5K联屏+10.25仪表+55英寸HUD+21.4后排吸顶", spk=32,
                comfort="front_rear", atmo=0, f4=3.5,
                adas="ads5_pro", hw_adas=dict(noa="city", lidar=1, chip="乾崑ADS5.0+WEWA2.0：896线主激光+3固态共34传感器", ev="A")),
    sources=["东风集团官网2026-12-09", "湖北日报2026-12-08", "腾讯新闻2026-12-08"],
    conf=["风阻/V2L缺△", "价格42.99 vs 预售43.99两说△——按上市指导价42.99落分"],
    trims=[
        dict(name="旗舰版（单一配置）", slug="taishan-2027-flagship", p0=42.99, price_note="上市指导价（2026-12-08上市即交付）", gate="✅", o=dict(bwh=120, rng=705)),
    ],
    note="中式旗舰大六座（5230×2025，轴距3120mm）；全域800V SiC（20min补能超500km）；双向16°后轮转向（半径5.4m）；C-NCAP超五星（高端大六座首个）；鸿蒙HarmonySpace 6.0；三电终身质保",
)
SERIES["yjx9ev-2026"] = dict(
    site_series="yjx9ev", gen="二代纯电版", energy="纯电", band="20万+", ev="A",
    common=dict(volts=800, charge_min=12, integration="全球首个量产千伏同轴电驱+1500V SiC（效率94.03%）", motor_kw=300, rwd=1, zero100=4.8,
                supplier="ningde", chem="LFP千伏超充", susp="双叉臂+多连杆", damp="双腔空悬+后轮主动转向7°", wheel=None,
                kwh=14.9, winter=None, v2l=None, wb=3120, frunk=146, trunk=None,
                bed="全备箱1514L", seats=6, bags=None, chip=None, scr=None, spk=None,
                comfort=None, atmo=0, f4=3.5,
                adas="ads5_pro", hw_adas=dict(noa="city", lidar=1, chip="乾崑ADS5+全系四激光雷达（城市NOA选装）", ev="A")),
    sources=["汽车之家车家号2026-11-27", "中国经济新闻网2026-11", "百度百科2026-12"],
    conf=["⚠️ 电池化学两说：磷酸铁锂vs三元△", "续航后驱705/四驱650分档△", "气囊数/轮毂/风阻缺△", "1000V千伏平台按800V满分口径（v3.4条款）"],
    trims=[
        dict(name="后驱 Max+", slug="yjx9ev-maxplus", p0=27.98, price_note="限时价（2026-11-27广州车展上市；下定叠加4.4万选装优惠至2026-12-27）", gate="✅", o=dict(rng=705)),
        dict(name="四驱 Ultra+", slug="yjx9ev-ultraplus", p0=31.98, price_note="限时价", gate="✅",
             o=dict(rng=650, motor_kw=450, rwd=0), note="450kW/680N·m 4.8s；鸿蒙HarmonySpace 6首发椅背精灵"),
    ],
    note="东风天擎智电千伏平台（华系首个千伏纯电）；600A千伏桩10-70%最快11分28秒；实测686.5km达成97.4%；整车+三电双终身质保；44处储物",
)
