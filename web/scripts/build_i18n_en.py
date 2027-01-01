#!/usr/bin/env python3
"""生成 web/src/data/i18n-en.json：英文展示名、七维、30 项、R 档、价位档与参数翻译表。"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "web"
OUT = WEB / "src" / "data" / "i18n-en.json"

DIMS = {
    "S": "Safety", "D": "Chassis & Handling", "A": "ADAS",
    "C": "Powertrain & Charging", "T": "Smart Cockpit", "P": "Space & Utility", "F": "Comfort & Build",
}
ITEMS = {
    "S1": "Body Structure & Airbags", "S2": "AEB / Active Braking", "S3": "Battery Pack Safety",
    "D1": "Suspension & Drivetrain", "D2": "Wheels & Control Arms", "D3": "Adaptive Damping / Air Suspension",
    "D4": "Cabin Noise Insulation", "D5": "Acceleration & Braking", "D6": "Ride & Handling Tuning",
    "A1": "ACC & Lane Assistance", "A2": "Highway / Urban NOA & Hardware", "A3": "Automated Parking",
    "C1": "Battery Capacity & Range", "C2": "Voltage Platform & Charging Rate", "C3": "E-Drive Integration & SiC",
    "C4": "Efficiency & Winter Range", "C5": "DC Fast Charging (30–80%)", "C6": "V2L Power Output",
    "C7": "Curb Weight & Lightweighting", "T1": "Cockpit SoC & Compute", "T2": "Displays, HUD & Smoothness",
    "T3": "Infotainment Ecosystem & Voice", "P1": "Wheelbase & Rear Legroom", "P2": "Frunk, Trunk & Storage",
    "P3": "Flat-Folding Seats / Bed Mode", "P4": "Seating Capacity & Layout", "F1": "Seat Ventilation, Heating & Massage",
    "F2": "Audio Brand & Speaker Count", "F3": "Ambient Lighting", "F4": "Interior Materials & Fit",
}
R_BANDS = {
    "super": "Best Value", "excellent": "Excellent", "normal": "Fair", "low": "Below Par", "floor": "Low Value",
}
PRICE_BANDS = {
    "lt10": "Under ¥100,000", "10to15": "¥100,000 – ¥150,000", "15to20": "¥150,000 – ¥200,000",
    "20to30": "¥200,000 – ¥300,000", "gte30": "Above ¥300,000",
}
ENERGY = {"纯电": "BEV", "纯电动": "BEV", "插混": "PHEV", "插电式混合动力": "PHEV", "增程": "EREV", "增程式": "EREV"}
SPEC_GROUPS = {
    "basic": "Overview", "dimensions": "Dimensions & Body", "powertrain": "Powertrain",
    "energy": "Battery, Range & Charging", "chassis-safety": "Chassis & Safety", "comfort-tech": "Comfort & Tech",
}
SPEC_SUBGROUPS = {
    "已收录核心参数": "Core Specifications", "基本参数": "General", "颜色": "Colors", "车身": "Body",
    "电动机": "Electric Motor", "发动机": "Engine", "变速箱": "Transmission", "底盘转向": "Chassis & Steering",
    "车轮制动": "Wheels & Brakes", "被动安全": "Passive Safety", "主动安全": "Active Safety",
    "驾驶操控": "Driving & Handling", "驾驶硬件": "ADAS Hardware", "驾驶功能": "ADAS Features",
    "电池/充电": "Battery & Charging", "外观/防盗": "Exterior & Security", "车外灯光": "Exterior Lighting",
    "天窗/玻璃": "Sunroof & Glass", "外后视镜": "Side Mirrors", "互联/智能化": "Connectivity & Smart Features",
    "方向盘/内后视镜": "Steering Wheel & Rearview Mirror", "车内充电": "In-Cabin Charging", "座椅配置": "Seats",
    "音响/车内灯光": "Audio & Interior Lighting", "空调/冰箱": "Climate & Fridge", "选装包": "Options Packages",
    "特色配置": "Special Features", "四驱/越野": "4WD & Off-Road",
}

LABELS = {
    "车型名称": "Model Name", "厂商指导价(元)": "MSRP (CNY)", "经销商报价": "Dealer Quote",
    "厂商": "Manufacturer", "简称": "Short Name", "级别": "Segment", "上市时间": "Launch Date",
    "能源类型": "Energy Type", "环保标准": "Emission Standard", "车身结构": "Body Style",
    "长*宽*高(mm)": "Length × Width × Height (mm)", "长度(mm)": "Length (mm)", "宽度(mm)": "Width (mm)",
    "高度(mm)": "Height (mm)", "轴距(mm)": "Wheelbase (mm)", "前轮距(mm)": "Front Track (mm)",
    "后轮距(mm)": "Rear Track (mm)", "接近角(°)": "Approach Angle (°)", "离去角(°)": "Departure Angle (°)",
    "最小离地间隙(mm)": "Minimum Ground Clearance (mm)", "空载最小离地间隙(mm)": "Unladen Ground Clearance (mm)",
    "满载最小离地间隙(mm)": "Laden Ground Clearance (mm)", "最小转弯半径(m)": "Turning Radius (m)",
    "车门开启方式": "Door Opening Style", "车门数(个)": "Number of Doors", "座位数(个)": "Number of Seats",
    "后备厢容积(L)": "Trunk Capacity (L)", "前备厢容积(L)": "Frunk Capacity (L)", "风阻系数(Cd)": "Drag Coefficient (Cd)",
    "整备质量(kg)": "Curb Weight (kg)", "最大满载质量(kg)": "Gross Vehicle Weight (kg)",
    "整车质保": "Vehicle Warranty", "首任车主质保政策": "First-Owner Warranty", "三电系统质保": "EV Powertrain Warranty",
    "三电首任车主质保政策": "First-Owner EV Powertrain Warranty", "外观颜色": "Exterior Colors", "内饰颜色": "Interior Colors",
    "发动机型号": "Engine Model", "发动机布局": "Engine Layout", "排量(L)": "Displacement (L)", "排量(mL)": "Displacement (mL)",
    "进气形式": "Aspiration", "气缸排列形式": "Cylinder Layout", "气缸数(个)": "Cylinders", "每缸气门数(个)": "Valves per Cylinder",
    "配气机构": "Valvetrain", "最大马力(Ps)": "Horsepower (Ps)", "最大功率(kW)": "Max Power (kW)",
    "最大功率转速(rpm)": "Max Power RPM (rpm)", "最大扭矩(N·m)": "Max Torque (N·m)", "最大扭矩转速(rpm)": "Max Torque RPM (rpm)",
    "最大净功率(kW)": "Max Net Power (kW)", "供油方式": "Fuel Delivery", "燃油标号": "Fuel Grade",
    "缸体材料": "Block Material", "缸盖材料": "Head Material", "变速箱类型": "Transmission Type",
    "挡位个数": "Number of Gears", "换挡形式": "Shifter Type", "驱动方式": "Drivetrain",
    "驱动电机数": "Drive Motor Count", "电机布局": "Motor Layout", "四驱形式": "4WD Type",
    "前悬架类型": "Front Suspension", "后悬架类型": "Rear Suspension", "助力类型": "Power Steering Type",
    "车体结构": "Body Construction", "前制动器类型": "Front Brake Type", "后制动器类型": "Rear Brake Type",
    "驻车制动类型": "Parking Brake Type", "前轮胎规格": "Front Tire Spec", "后轮胎规格": "Rear Tire Spec",
    "备胎规格": "Spare Tire Spec", "轮圈材质": "Wheel Material", "官方0-100km/h加速(s)": "Official 0–100 km/h (s)",
    "官方0-50km/h加速(s)": "Official 0–50 km/h (s)", "官方100-0km/h制动(m)": "Official 100–0 km/h Braking (m)",
    "最高车速(km/h)": "Top Speed (km/h)", "WLTC综合油耗(L/100km)": "WLTC Fuel Consumption (L/100km)",
    "最低荷电状态油耗(L/100km)CLTC": "CS Fuel Consumption CLTC (L/100km)",
    "最低荷电状态油耗(L/100km)WLTC": "CS Fuel Consumption WLTC (L/100km)",
    "最低荷电状态油耗(L/100km)NEDC": "CS Fuel Consumption NEDC (L/100km)",
    "油电综合燃料消耗量(L/100km)": "Combined Fuel Consumption (L/100km)",
    "电能当量燃料消耗量(L/100km)": "Electricity-Equivalent Fuel Consumption (L/100km)",
    "电动机(Ps)": "Electric Motor (Ps)", "电动机总功率(kW)": "Total Motor Power (kW)",
    "电动机总马力(Ps)": "Total Motor Power (Ps)", "电动机总扭矩(N·m)": "Total Motor Torque (N·m)",
    "前电动机品牌": "Front Motor Brand", "前电动机型号": "Front Motor Model",
    "前电动机最大功率(kW)": "Front Motor Max Power (kW)", "前电动机最大扭矩(N·m)": "Front Motor Max Torque (N·m)",
    "后电动机品牌": "Rear Motor Brand", "后电动机型号": "Rear Motor Model",
    "后电动机最大功率(kW)": "Rear Motor Max Power (kW)", "后电动机最大扭矩(N·m)": "Rear Motor Max Torque (N·m)",
    "电机类型": "Motor Type", "电池类型": "Battery Type", "电芯品牌": "Battery Cell Brand",
    "电池能量(kWh)": "Battery Capacity (kWh)", "电池能量密度(Wh/kg)": "Battery Energy Density (Wh/kg)",
    "电池冷却方式": "Battery Cooling Method", "电池预加热": "Battery Pre-Conditioning",
    "电池特有技术": "Battery Technology", "电池租用服务": "Battery Rental (BaaS)",
    "电池租用服务（85kWh电池包）": "Battery Rental (85 kWh Pack)",
    "电池快充时间(小时)": "DC Fast Charge Time (h)", "电池快充时间(分钟)": "DC Fast Charge Time (min)",
    "电池快充电量范围(%)": "DC Fast Charge SOC Range (%)", "电池慢充时间(小时)": "AC Slow Charge Time (h)",
    "电池慢充电量范围(%)": "AC Slow Charge SOC Range (%)", "快充功能": "DC Fast Charging",
    "快充功率(kW)": "DC Fast Charge Power (kW)", "快充接口位置": "DC Fast Charge Port Location",
    "慢充接口位置": "AC Charge Port Location", "CLTC纯电续航里程(km)": "CLTC Electric Range (km)",
    "CLTC综合续航(km)": "CLTC Combined Range (km)", "WLTC纯电续航里程(km)": "WLTC Electric Range (km)",
    "百公里耗电量(kWh/100km)": "Energy Consumption (kWh/100km)", "对外放电": "V2L Discharge",
    "对外交流放电功率(kW)": "V2L AC Output (kW)", "换电": "Battery Swap", "高压平台（V）": "HV Platform (V)",
    "高压快充": "HV Fast Charging", "ABS防抱死": "ABS", "制动力分配(EBD/CBC等)": "Brakeforce Distribution (EBD/CBC)",
    "刹车辅助(EBA/BAS/BA等)": "Brake Assist (BA/EBA)", "牵引力控制(ASR/TCS/TRC等)": "Traction Control (TCS/ASR)",
    "车身稳定控制(ESC/ESP/DSC等)": "Electronic Stability Control (ESC)", "胎压监测功能": "Tire Pressure Monitoring",
    "安全带未系提醒": "Seatbelt Reminder", "ISOFIX儿童座椅接口": "ISOFIX Child Seat Anchors",
    "车道偏离预警系统": "Lane Departure Warning", "车道保持辅助系统": "Lane Keeping Assist",
    "车道居中保持": "Lane Centering", "主动刹车/主动安全系统": "Autonomous Emergency Braking",
    "前方碰撞预警": "Forward Collision Warning", "后方碰撞预警": "Rear Collision Warning", "DOW开门预警": "Door Open Warning",
    "倒车车侧预警系统": "Rear Cross-Traffic Alert", "并线辅助": "Blind Spot Monitoring",
    "疲劳驾驶提示": "Driver Fatigue Alert", "道路救援呼叫": "Roadside Assistance Call",
    "道路交通标识识别": "Traffic Sign Recognition", "信号灯识别": "Traffic Light Recognition",
    "低速行车警告": "Low-Speed Pedestrian Alert", "防侧翻系统": "Rollover Mitigation", "上坡辅助": "Hill Start Assist",
    "陡坡缓降": "Hill Descent Control", "可变悬架功能": "Adaptive Suspension", "空气悬架": "Air Suspension",
    "电磁感应悬架": "Magnetic Ride Suspension", "魔毯智能悬架": "Predictive Air Suspension",
    "能量回收系统": "Regenerative Braking", "自动驻车": "Auto Hold", "巡航系统": "Cruise Control",
    "辅助驾驶等级": "ADAS Level", "辅助驾驶系统": "ADAS System", "辅助驾驶芯片": "ADAS Chip",
    "辅助驾驶路段": "ADAS Operating Domain", "辅助驾驶灯": "ADAS Status Light", "辅助变道": "Automated Lane Change",
    "辅助匝道自动驶出(入)": "Automated Ramp Entry/Exit", "辅助泊车入位": "Automated Parking Assist",
    "遥控泊车": "Remote Parking", "记忆泊车": "Memory Parking", "循迹倒车": "Reverse Trace Assist",
    "远程召唤": "Remote Summon", "单踏板模式": "One-Pedal Driving", "驾驶模式切换": "Drive Mode Selection",
    "起步提醒": "Start Reminder", "驾驶辅助影像": "Driving Camera View", "透明底盘/540度影像": "540° Transparent Chassis View",
    "前/后驻车雷达": "Front & Rear Parking Sensors", "前方感知摄像头": "Forward Camera",
    "前方感知摄像头像素": "Forward Camera Resolution", "前方最大探测距离": "Forward Detection Range",
    "环境感知摄像头像素": "Surround Camera Resolution", "环视摄像头像素": "Surround Camera Resolution",
    "摄像头数量": "Camera Count", "车内摄像头数量": "In-Cabin Camera Count", "车外扬声器数量": "Exterior Speaker Count",
    "超声波雷达数量": "Ultrasonic Sensor Count", "毫米波雷达数量": "mmWave Radar Count", "激光雷达数量": "LiDAR Count",
    "激光雷达线数": "LiDAR Channels", "激光雷达点云数量": "LiDAR Point Rate", "激光雷达品牌": "LiDAR Brand",
    "激光雷达10%反射率探测距离": "LiDAR Range (10% Reflectivity)", "芯片总算力": "Total Compute (TOPS)",
    "车机智能芯片": "Cockpit SoC", "车机系统内存(GB)": "Cockpit RAM (GB)", "车机系统存储(GB)": "Cockpit Storage (GB)",
    "车载智能系统": "Infotainment OS", "中控彩色屏幕": "Color Touchscreen", "中控屏幕尺寸": "Center Screen Size",
    "中控屏幕类型": "Center Screen Type", "中控屏幕分辨率": "Center Screen Resolution",
    "中控液晶屏分屏显示": "Split-Screen Display", "全液晶仪表盘": "Digital Instrument Cluster",
    "液晶仪表尺寸": "Instrument Cluster Size", "仪表盘屏幕分辨率(px)": "Cluster Resolution (px)",
    "行车电脑显示屏幕": "Trip Computer Display", "HUD抬头显示": "Head-Up Display", "HUD抬头数字显示": "HUD Digital Display",
    "HUD抬头尺寸": "HUD Size", "HALO交互屏": "Halo Interactive Display", "后排液晶屏幕": "Rear Display",
    "后排液晶屏幕尺寸": "Rear Display Size", "后排液晶屏幕分辨率": "Rear Display Resolution",
    "后排多媒体屏幕数量": "Rear Screen Count", "后排控制多媒体": "Rear Multimedia Controls",
    "多媒体/充电接口": "Media / Charging Ports", "USB/Type-C接口数量": "USB / Type-C Port Count",
    "USB/Type-C最大充电功率": "Max USB / Type-C Power", "手机无线充电功能": "Wireless Phone Charging",
    "手机无线充电功率": "Wireless Charging Power", "行李厢12V电源接口": "Cargo 12V Outlet",
    "蓝牙/车载电话": "Bluetooth / Phone", "手机互联/映射": "Smartphone Mirroring", "车联网": "Telematics",
    "4G/5G网络": "4G / 5G Network", "Wi-Fi热点": "Wi-Fi Hotspot", "OTA升级": "OTA Updates",
    "卫星导航系统": "Satellite Navigation", "导航路况信息显示": "Live Traffic Info", "地图品牌": "Map Provider",
    "语音助手唤醒词": "Voice Wake Word", "语音免唤醒词": "Wake-Word-Free Voice", "语音分区域唤醒识别": "Zone Voice Recognition",
    "语音识别控制系统": "Voice Recognition", "语音连续识别": "Continuous Voice Recognition",
    "可见即可说": "See-and-Say Voice Control", "声纹识别": "Voiceprint Recognition", "面部识别": "Facial Recognition",
    "应用商店": "App Store", "车载KTV": "In-Car Karaoke", "模拟声浪": "Simulated Engine Sound",
    "主动降噪": "Active Noise Cancellation", "扬声器品牌名称": "Speaker Brand", "扬声器数量": "Speaker Count",
    "杜比全景声(Dolby Atmos)": "Dolby Atmos", "车内环境氛围灯": "Ambient Lighting", "主动式环境氛围灯": "Active Ambient Light",
    "场景灯语": "Lighting Signature", "方向盘材质": "Steering Wheel Material", "方向盘位置调节": "Steering Column Adjustment",
    "多功能方向盘": "Multifunction Steering Wheel", "方向盘加热": "Heated Steering Wheel",
    "方向盘记忆": "Steering Wheel Memory", "方向盘离手检测": "Hands-Off Detection", "内后视镜功能": "Rearview Mirror Features",
    "电子外后视镜功能": "Digital Side Mirror Features", "电子外后视镜显示屏": "Digital Side Mirror Display",
    "外后视镜功能": "Side Mirror Features", "车内化妆镜": "Vanity Mirrors", "座椅材质": "Seat Material",
    "主/副驾驶座电动调节": "Front Power Seats", "主座椅调节方式": "Driver Seat Adjustments",
    "副座椅调节方式": "Passenger Seat Adjustments", "副座椅调节方式": "Passenger Seat Adjustments",
    "前排座椅功能": "Front Seat Features", "第二排座椅功能": "Second-Row Seat Features",
    "第二排座椅电动调节": "Second-Row Power Seats", "第二排座椅调节": "Second-Row Seat Adjustments",
    "后排座椅放倒形式": "Rear Seat Folding", "零重力座椅": "Zero-Gravity Seats", "电动座椅记忆功能": "Seat Memory",
    "前排中间气囊": "Front Center Airbag", "主/副驾驶座安全气囊": "Front Airbags",
    "前/后排侧气囊": "Side Airbags", "前/后排头部气囊(气帘)": "Curtain Airbags", "膝部气囊": "Knee Airbags",
    "前/后电动车窗": "Power Windows", "车窗一键升降功能": "One-Touch Windows", "车窗防夹手功能": "Anti-Pinch Windows",
    "天窗类型": "Sunroof Type", "天窗电动遮阳帘": "Power Sunshade", "后排侧隐私玻璃": "Rear Privacy Glass",
    "侧窗多层隔音玻璃": "Acoustic Glass", "无框设计车门": "Frameless Doors", "隐藏电动门把手": "Flush Door Handles",
    "电动吸合车门": "Soft-Close Doors", "电动后备厢": "Power Tailgate", "电动后备厢位置记忆": "Tailgate Position Memory",
    "车顶行李架": "Roof Rails", "拖挂钩": "Tow Hook", "发动机电子防盗": "Engine Immobilizer",
    "车内中控锁": "Central Locking", "钥匙类型": "Key Type", "无钥匙启动系统": "Keyless Start",
    "无钥匙进入功能": "Keyless Entry", "远程启动功能": "Remote Start", "手机APP远程功能": "Mobile App Controls",
    "近光灯光源": "Low Beam Source", "远光灯光源": "High Beam Source", "LED日间行车灯": "LED DRL",
    "自适应远近光": "Adaptive High Beam", "自动头灯": "Auto Headlights", "大灯高度可调": "Headlight Leveling",
    "大灯延时关闭": "Follow-Me-Home Lights", "转向辅助灯": "Cornering Lights", "车前雾灯": "Front Fog Lights",
    "后雨刷": "Rear Wiper", "感应雨刷功能": "Rain-Sensing Wipers", "后排出风口": "Rear Air Vents",
    "空调温度控制方式": "Climate Control", "后排独立空调": "Rear Climate Control", "温度分区控制": "Multi-Zone Climate",
    "车内PM2.5过滤装置": "PM2.5 Filter", "车载空气净化器": "Air Purifier", "车内香氛装置": "Fragrance System",
    "车载冰箱": "Car Fridge", "热泵空调": "Heat Pump", "空气质量监测": "Air Quality Sensor",
    "前/后中央扶手": "Center Armrests", "后排杯架": "Rear Cupholders", "后排小桌板": "Rear Tables",
    "ETC装置": "ETC Transponder", "内置行车记录仪": "Built-in Dashcam", "哨兵模式/千里眼": "Sentry Mode",
    "胎压显示": "Tire Pressure Display", "ABS防抱死": "ABS",
    "副驾驶位后排可调节按钮": "Passenger Seat Boss Switch", "后座出风口": "Rear Air Vents",
    "智趣交互选装包": "Smart Interaction Package", "心想事橙选装包": "Orange Accent Package",
    "变速箱": "Transmission", "发动机": "Engine", "油箱容积(L)": "Fuel Tank Capacity (L)",
    "高精定位": "High-Precision Positioning", "主动闭合式进气格栅": "Active Grille Shutters",
    "车内生物监测系统": "In-Cabin Life Detection", "触摸式阅读灯": "Touch Reading Lights",
    "黑武士升级套装": "Black Edition Upgrade", "Ultra SE智能升级包": "Ultra SE Smart Upgrade",
    "Ultra智能升级包": "Ultra Smart Upgrade", "外观套件": "Exterior Styling Package",
    "尊享套装": "Premium Package", "探索套装": "Explorer Package",
    "后排舒享娱乐套装": "Rear Comfort & Entertainment Pack",
    "黑骑士主题豪华内饰套装": "Black Knight Luxury Interior Pack",
    "AR-HUD增强现实抬头显示": "AR-HUD", "功放最大输出功率(W)": "Amplifier Max Output (W)",
    "扬声器布局": "Speaker Layout", "礼遇臻选座椅套装": "Premium Seat Package",
    "智感视听升级套装": "Smart Audio-Visual Package",
    "爆胎稳行系统": "Blowout Stability Control", "科技包": "Technology Package", "续航包": "Range Package",
}

TOKENS = [
    ("全场景领航辅助(NOA)订阅￥320/月", "Highway/Urban NOA Subscription ¥320/mo"),
    ("全域领航辅助（NOP+）订阅￥380/月", "NOP+ Subscription ¥380/mo"),
    ("电池租用服务", "Battery Rental"), ("低风阻轮毂", "Aero Wheels"), ("五辐轮毂", "Spoke Wheels"),
    ("英寸", "-in "), ("闪充时间", " Flash Charge "), ("分钟", " min"), ("升级包", " Upgrade"),
    ("选装包", " Option"), ("套装", " Package"), ("包", " Pack"),
]
VALUE_MAP = {
    "标配": "Standard", "选装": "Optional", "无": "None", "未标注": "Not specified",
    "暂无报价": "Price on request", "-": "—", "": "—", "支持": "Yes", "不支持": "No",
    "前标配/后标配": "Front std / Rear std", "主标配/副标配": "Driver std / Passenger std",
    "前排": "Front row", "后排": "Rear row", "全车": "All rows", "纯电动": "BEV",
    "插电混动": "PHEV", "增程式": "EREV", "后驱": "RWD", "前驱": "FWD", "四驱": "AWD",
    "单电机": "Single motor", "双电机": "Dual motors", "承载式": "Unibody", "平开门": "Conventional doors",
    "电动助力": "Electric steering", "电动车单速变速箱": "Single-speed EV gearbox",
    "固定齿比变速箱": "Fixed-ratio gearbox", "比例放倒": "Split-folding", "整体放倒": "One-piece folding",
    "铝合金": "Aluminum alloy", "钢": "Steel", "通风盘式": "Ventilated disc", "盘式": "Disc",
    "鼓式": "Drum", "电子驻车": "Electronic parking brake", "触控液晶屏": "Touchscreen LCD",
    "LED": "LED", "卤素": "Halogen", "皮质": "Leather", "真皮": "Genuine leather", "仿皮": "Synthetic leather",
    "织物": "Fabric", "永磁/同步": "PMSM synchronous", "磷酸铁锂电池": "LFP battery", "三元锂电池": "NMC battery",
    "液冷": "Liquid cooling", "风冷": "Air cooling", "国VI": "China VI", "彩色": "Color",
    "自动空调": "Automatic climate control", "手动空调": "Manual AC", "高德": "Amap", "大众": "Volkswagen",
    "前标配/后-": "Front std / Rear none", "前无/后标配": "Front none / Rear std",
    "主标配/副-": "Driver std / Passenger none",
    "插电式混合动力": "PHEV", "前置前驱": "Front-engine FWD", "前置": "Front", "后置": "Rear",
    "前置+后置": "Front + Rear", "后置后驱": "Rear-motor RWD", "电动四驱": "Electric AWD", "双电机四驱": "Dual-motor AWD",
    "手刹": "Handbrake", "三厢车": "Sedan", "两厢车": "Hatchback", "微型车": "Mini car", "小型车": "Subcompact car",
    "紧凑型SUV": "Compact SUV", "小型SUV": "Small SUV", "中型SUV": "Mid-size SUV", "中大型车": "Mid-to-large car",
    "3门4座两厢车": "3-door, 4-seat hatchback", "4门5座三厢车": "4-door, 5-seat sedan",
    "5门5座两厢车": "5-door, 5-seat hatchback", "5门5座SUV": "5-door, 5-seat SUV",
    "三年或12万公里": "3 years or 120,000 km", "四年或10万公里": "4 years or 100,000 km",
    "五年或12万公里": "5 years or 120,000 km", "六年或15万公里": "6 years or 150,000 km",
    "八年或12万公里": "8 years or 120,000 km", "八年或16万公里": "8 years or 160,000 km",
    "终身质保/非营运（责任免除条款以官方为准）": "Lifetime warranty / non-commercial use (see official exclusions)",
    "麦弗逊式独立悬架": "MacPherson independent suspension", "双叉臂式独立悬架": "Double-wishbone independent suspension",
    "双球节麦弗逊式独立悬架": "Double-ball-joint MacPherson independent suspension",
    "五连杆式独立悬架": "5-link independent suspension", "四连杆式独立悬架": "4-link independent suspension",
    "多连杆式独立悬架": "Multi-link independent suspension",
    "拖曳臂式非独立悬架": "Trailing-arm torsion-beam suspension", "扭力梁式非独立悬架": "Torsion-beam non-independent suspension",
    "电动调节、后视镜加热": "Power adjustable, heated mirrors",
    "电动调节、电动折叠、后视镜加热、锁车自动折叠": "Power adjustable, power folding, heated, auto-fold on lock",
    "电动调节、电动折叠、后视镜记忆、后视镜加热、倒车自动下翻、锁车自动折叠": "Power adjustable, power folding, memory, heated, reverse tilt, auto-fold on lock",
    "电动调节、电动折叠、后视镜加热、倒车自动下翻、锁车自动折叠": "Power adjustable, power folding, heated, reverse tilt, auto-fold on lock",
    "前后调节、靠背调节": "Fore/aft, backrest",
    "前后调节、靠背调节、高低调节(2向)": "Fore/aft, backrest, height (2-way)",
    "前后调节、靠背调节、高低调节(4向)": "Fore/aft, backrest, height (4-way)",
    "前后调节、靠背调节、高低调节(2向)、腰部支撑(4向)": "Fore/aft, backrest, height (2-way), lumbar (4-way)",
    "前后调节、靠背调节、高低调节(4向)、腰部支撑(4向)": "Fore/aft, backrest, height (4-way), lumbar (4-way)",
    "前后调节、靠背调节、高低调节(2向)、腿托调节、腰部支撑(4向)": "Fore/aft, backrest, height (2-way), leg rest, lumbar (4-way)",
    "前后调节、靠背调节、高低调节(4向)、腿托调节、腰部支撑(4向)": "Fore/aft, backrest, height (4-way), leg rest, lumbar (4-way)",
    "加热": "Heated", "加热、通风": "Heated, ventilated", "加热、通风、按摩": "Heated, ventilated, massage",
    "加热、通风、按摩(仅驾驶位)": "Heated, ventilated, massage (driver only)",
    "加热、通风、头枕扬声器(仅驾驶位)": "Heated, ventilated, headrest speakers (driver only)",
    "加热、通风、按摩、头枕扬声器(仅驾驶位)": "Heated, ventilated, massage, headrest speakers (driver only)",
    "主驾位": "Driver seat", "主驾驶": "Driver", "主驾驶位": "Driver seat", "驾驶位": "Driver side",
    "副驾驶位": "Front passenger seat", "主驾位、副驾驶": "Driver & passenger", "驾驶位、副驾驶位": "Driver & passenger seats",
    "主驾驶+照明灯、副驾驶+照明灯": "Driver + light, passenger + light",
    "第一排": "First row", "双区域": "2 zones", "四区域": "4 zones", "多色": "Multi-color",
    "手动防眩目": "Manual anti-dazzle", "自动防眩目": "Auto-dimming", "自动防眩目、流媒体": "Auto-dimming, streaming",
    "倒车影像": "Reversing camera", "360度全景影像": "360-degree camera",
    "360度全景影像、车侧盲区影像": "360-degree camera, blind-spot view",
    "单目": "Monocular", "双目": "Binocular", "三目": "Tri-camera",
    "定速巡航": "Cruise control", "全速自适应巡航": "Full-speed adaptive cruise",
    "不可开启全景天窗": "Fixed panoramic sunroof", "可开启全景天窗": "Opening panoramic sunroof",
    "分段式不可开启天窗": "Segmented fixed sunroof",
    "胎压报警": "Tire pressure warning", "胎压显示": "Tire pressure display",
    "遥控钥匙": "Remote key", "蓝牙钥匙、NFC/RFID钥匙": "Bluetooth key, NFC/RFID key",
    "遥控钥匙、蓝牙钥匙": "Remote & Bluetooth key",
    "遥控钥匙、蓝牙钥匙、NFC/RFID钥匙": "Remote, Bluetooth, NFC/RFID keys",
    "蓝牙钥匙、UWB数字钥匙、NFC/RFID钥匙": "Bluetooth, UWB digital, NFC/RFID keys",
    "蓝牙钥匙、星闪钥匙": "Bluetooth, NearLink keys",
    "无级变速": "CVT", "E-CVT无级变速": "E-CVT", "电子无级变速箱(E-CVT)": "Electronic CVT (E-CVT)",
    "混合动力专用变速箱(DHT)": "Hybrid DHT", "1挡DHT": "1-speed DHT",
    "电子式旋钮换挡": "Rotary shifter", "电子式怀挡换挡": "Column shifter",
    "手动上下+前后调节": "Manual tilt & telescopic", "电动上下+前后调节": "Power tilt & telescopic",
    "悬架软硬调节": "Adjustable damping firmness", "涡轮增压": "Turbocharged", "自然吸气": "Naturally aspirated",
    "直喷": "Direct injection", "多点电喷": "Multi-point injection", "横置": "Transverse",
    "92号": "RON 92", "直冷": "Direct refrigerant cooling", "塑料": "Plastic", "皮/织物混搭": "Leather / fabric mix",
    "运动风格": "Sport style", "补胎工具": "Tire repair kit",
    "车左后侧": "Rear left", "车右后侧": "Rear right", "车右前侧": "Front right",
    "雨量感应式": "Rain-sensing", "城市路段、高速路段": "Urban, highway", "高速路段": "Highway",
    "原厂互联/映射": "OEM smartphone integration", "中型车": "Mid-size car",
    "5门5座掀背车": "5-door, 5-seat hatchback", "掀背车": "Hatchback", "硬顶跑车": "Hardtop coupe",
    "跑车": "Sports car", "汽油": "Petrol (ICE)", "2门2座硬顶跑车": "2-door, 2-seat coupe",
    "8挡湿式双离合": "8-speed wet dual-clutch", "湿式双离合变速箱(DCT)": "Wet dual-clutch (DCT)",
    "中置后驱": "Mid-engine RWD", "电子液压助力": "Electro-hydraulic steering", "95号": "RON 95",
    "混合喷射": "Combined injection", "单区域": "Single zone", "单色": "Single color",
    "电子挡把换挡": "Electronic shift lever", "三年不限公里": "3 years, unlimited km",
    "巨一动力": "JEE Power", "地平线征程6H": "Horizon Journey 6H", "行云智能辅助驾驶": "Xingyun ADAS",
    "一汽-大众": "FAW-Volkswagen", "莲花跑车(进口)": "Lotus Cars (Import)", "你好，大众": "\"Hello, Volkswagen\"",
    "支持CarPlay、原厂互联/映射、支持HUAWEI HiCar、支持Carlink": "CarPlay, OEM integration, HUAWEI HiCar, Carlink",
    "选装：驾驶位、副驾驶位": "Optional: driver & front passenger",
    "包含：前排座椅迎宾记忆功能、外后视镜记忆、前排座椅一键成床、后排小桌板": "Includes: front seat welcome memory, mirror memory, one-touch front seat bed mode, rear folding table",
    "包含：AURA SOUND沉浸式环绕音响系统(14扬)、OMS车内监测系统": "Includes: AURA SOUND surround audio (14 speakers), OMS in-cabin monitoring",
    "包含：辅助驾驶图灵AI芯片*2颗、第二代VLA": "Includes: 2 Turing AI ADAS chips, 2nd-gen VLA",
    "运动、经济": "Sport, Eco", "运动、标准/舒适": "Sport, Standard/Comfort",
    "运动、经济、标准/舒适": "Sport, Eco, Standard/Comfort",
    "运动、经济、标准/舒适、雪地": "Sport, Eco, Standard/Comfort, Snow",
    "运动、经济、标准/舒适、自定义/个性化": "Sport, Eco, Standard/Comfort, Custom",
    "运动、经济、标准/舒适、雪地、自定义/个性化": "Sport, Eco, Standard/Comfort, Snow, Custom",
    "你好，小迪": "\"Hello, Di\"", "你好，小P": "\"Hey, XPENG\"", "你好，银河": "\"Hello, Galaxy\"", "小乐小乐": "\"Hey, ONVO\"",
    "小塔小塔": "\"Hey, Avatr\"",
    "刀片电池": "BYD Blade Battery", "第二代刀片电池": "2nd-gen Blade Battery", "神盾电池": "Aegis Battery",
    "神行超充电池": "Shenxing supercharging battery", "5C超充AI电池": "5C ultra-fast AI battery",
    "骁遥超级增混电池": "Xiaoyao super EREV battery",
    "图灵": "Turing AI chip", "地平线征程J6M": "Horizon Journey J6M", "神玑NX9031": "Shenji NX9031",
    "千里浩瀚H3": "Qianli Haohan H3", "高通骁龙8295P": "Qualcomm Snapdragon 8295P",
    "华为乾崑智驾ADS": "Huawei Qiankun ADS", "天玑AIOS": "Tianji AIOS", "XOS天玑": "XPENG XOS Tianji",
    "星驱动力": "Xingqu powertrain", "亿纬动力": "EVE Power", "武汉小鹏": "XPENG (Wuhan)",
    "重庆青山": "Chongqing Qingshan", "江苏耀宁": "Jiangsu Yaonin", "吉利汽车": "Geely Auto",
    "小鹏汽车": "XPeng Motors", "长安汽车": "Changan Auto", "阿维塔科技": "Avatr Technology", "蔚来": "NIO", "蔚来动力": "NIO Power",
    "宁德时代(江苏时代)": "CATL (Jiangsu)", "宁德时代(江苏时代)、宁德时代(四川时代)": "CATL (Jiangsu), CATL (Sichuan)",
    "宁德时代(江苏时代)、宁德时代(中州时代)、中创新航": "CATL (Jiangsu), CATL (Zhongzhou), CALB",
    "高德、华为Petal": "Amap, Huawei Petal Maps",
    "DEVIALET帝瓦雷": "Devialet", "Meridian英国之宝": "Meridian", "Infinity燕飞利仕": "Infinity",
    "Coconut 椰子": "Coconut OS", "Coconut+ 椰子": "Coconut+ OS",
    "1.5L 101马力 L4": "1.5L 101 hp I4", "1.5L 112马力 L4": "1.5L 112 hp I4",
    "1.5L 126马力 L4": "1.5L 126 hp I4", "1.5T 156马力 L4": "1.5T 156 hp I4",
    "增程器 150马力": "Range extender 150 hp",
    "包含：18英寸低风阻轮毂": "Includes: 18-inch low-drag wheels",
    "包含：20英寸五辐轮毂配255/45 R20 高性能品牌轮胎": "Includes: 20-inch 5-spoke wheels with 255/45 R20 performance tires",
    "包含：电池能量29.8kWh": "Includes: 29.8 kWh battery pack",
    "包含：车价减86000元，月租金899元": "Includes: ¥86,000 off purchase price, ¥899/mo rental",
    "包含：车价减86000元，60kWh电池包月租金599元，85kWh电池包月租金899元": "Includes: ¥86,000 off purchase price; 60 kWh pack ¥599/mo, 85 kWh pack ¥899/mo",
    "包含：L2基础驾驶辅助、全景天窗、16扬FlymeSound无界之声、10.2英寸全液晶仪表": "Includes: L2 driver assistance, panoramic sunroof, 16-speaker FlymeSound audio, 10.2-inch digital cluster",
    "包含：NAPPA真皮座椅、NAPPA真皮方向盘、Dinamica超纤绒类麂皮顶棚": "Includes: Nappa leather seats, Nappa leather steering wheel, Dinamica microsuede headliner",
    "包含：辅助驾驶图灵AI芯片*2颗（有效算力 1500TOPS）": "Includes: 2 Turing AI ADAS chips (1500 TOPS effective compute)",
    "包含：辅助驾驶图灵AI芯片*2颗（有效算力 1500TOPS）、第二代VLA": "Includes: 2 Turing AI ADAS chips (1500 TOPS effective compute), 2nd-gen VLA",
    "包含：辅助驾驶图灵AI芯片*2颗（有效算力 1500TOPS）、第二代VLA、OMS舱内摄像头": "Includes: 2 Turing AI ADAS chips (1500 TOPS effective compute), 2nd-gen VLA, OMS in-cabin camera",
    "包含：辅助驾驶图灵AI芯片*2颗、智能座舱图灵AI芯片*1颗、小P管家、第二代VLA、OMS舱内摄像头、面容ID录入及管理": "Includes: 2 Turing ADAS chips, 1 Turing cockpit chip, XPENG AI assistant, 2nd-gen VLA, OMS in-cabin camera, Face ID enrollment & management",
    "包含：红绿灯路口通行、环岛通行、无红绿灯路口通行、开放路口通行、动态车道（可变转向车道、潮汐车道、公交专用道和多乘员车道等）通行、雨天模式": "Includes: signalized & unsignalized junctions, roundabouts, open junctions, dynamic lanes (variable-turn, tidal, bus & HOV lanes), rain mode",
    "包含：在全场景领航辅助（NOA）基础上增加：车位及常用区域收藏点到点领航、全场景人机共驾、全国ETC通行、高速紧急自主靠边停车、城区领航换电（PSP)、在智能车道巡航 (AP)基础上增加：城市道路路口识别及左右转": "Includes: full-scenario NOA plus saved point-to-point navigation, human-AI co-driving, nationwide ETC, highway emergency pull-over, urban battery-swap navigation (PSP), and urban intersection recognition & turns over AP",
    "包含：暗夜黑车漆、黑色套件（前后车标/字母标、水切、前翼子板/前门智能驾驶摄像头装饰件）、20英寸熏黑五辐轮毂（配255/45 R20 高性能品牌静音轮胎）、黑色卡钳": "Includes: dark-black paint, black trim pack (badges, beltline trim, fender/camera trim), 20-inch smoked 5-spoke wheels (255/45 R20 quiet performance tires), black calipers",
    "包含：曜夜黑Nappa座椅&透色打孔工艺+肩部麂皮材质+进口Alcantara®材质+真皮方向盘+高级木纹饰板+超纤绒顶棚+红黑双色安全带": "Includes: black Nappa seats with perforated two-tone finish, suede shoulder inserts, Alcantara®, leather wheel, wood trim, microsuede headliner, red/black belts",
    "包含：17.3英寸3K影院级天空娱乐屏+前后两段式车顶遮阳帘、6L智能冷暖箱（冷饮/药妆/温奶/养生四种专属模式）、后排右侧折叠桌板&地图袋": "Includes: 17.3-inch 3K rear entertainment screen with dual sunshades, 6L climate-controlled box (4 modes), rear-right folding table & map pocket",
    "选装：13.8英寸": "Optional: 13.8-inch", "选装：1个": "Optional: 1", "选装：2个": "Optional: 2",
    "选装：单目": "Optional: monocular", "选装：双6.7英寸": "Optional: dual 6.7-inch",
    "选装：可开启全景天窗": "Optional: opening panoramic sunroof",
    "选装：城市路段、高速路段": "Optional: urban, highway",
    "选装：头枕扬声器(仅驾驶位)": "Optional: headrest speaker (driver only)",
}



def auto_label_en(zh: str) -> str:
    latin = " ".join(re.findall(r"[A-Za-z0-9]+(?:[.+%/°-][A-Za-z0-9]+)*", zh))
    clean_latin = re.sub(r"\s+", " ", latin).strip()
    known = {
        "座椅": "Seats", "第三排": "Third Row", "第二排": "Second Row", "后排": "Rear Row", "前排": "Front Row",
        "音响": "Audio", "套装": "Package", "包": "Package", "动力": "Powertrain", "扭矩": "Torque",
        "马力": "Horsepower", "功率": "Power", "电源": "Power Outlet", "系统": "System", "功能": "Feature",
        "灯光": "Lighting", "悬挂": "Suspension", "悬架": "Suspension", "空气": "Air", "后备厢": "Trunk",
        "放电": "Discharge", "屏幕": "Display", "玻璃": "Glass", "转向": "Steering", "隔音": "Sound Insulation",
        "按摩": "Massage", "调节": "Adjustment", "配置": "Feature", "智能": "Smart", "豪华": "Luxury",
    }
    words = []
    for k, v in sorted(known.items(), key=lambda kv: -len(kv[0])):
        if k in zh and v not in words:
            words.append(v)
    if clean_latin and len(clean_latin) >= 2:
        return (clean_latin + " " + " ".join(words)).strip() or "Vehicle Feature"
    return " ".join(words) if words else "Vehicle Feature"


def auto_value_en(zh: str, label: str = "", model_name_en: str | None = None) -> str:
    s = value_en(zh, label, model_name_en)
    if not re.search(r"[\u4e00-\u9fff]", s):
        return s
    # 通用术语二次替换
    common = [
        ("前排座椅迎宾记忆功能", "front seat welcome memory"), ("一键成床", "one-touch bed mode"),
        ("小桌板", "folding table"), ("后视镜记忆", "mirror memory"), ("记忆功能", "memory"),
        ("双腔闭式空气悬架", "dual-chamber closed air suspension"), ("双腔", "dual-chamber"),
        ("品牌轮胎", "brand tires"), ("矩阵ADB大灯", "matrix ADB headlights"), ("ADB", "ADB"),
        ("随动转向", "adaptive steering"), ("AFS", "AFS"), ("流水转向灯功能", "sequential turn signals"),
        ("天际屏", "skyline display"), ("一体式", "integrated "), ("二排娱乐屏", "2nd-row entertainment screen"),
        ("娱乐屏", "entertainment screen"), ("石墨烯加热", "graphene heating"), ("律动氛围灯", "ambient lighting"),
        ("电源", "power outlet"), ("隔音玻璃", "acoustic glass"), ("隐私玻璃", "privacy glass"),
        ("沉浸式环绕音响系统", "immersive surround audio"), ("音响系统", "audio system"), ("扬声器", "speakers"),
        ("扬", "-speaker"), ("车内监测", "in-cabin monitoring"), ("监测", "monitoring"), ("系统", "system"),
        ("单目", "monocular"), ("双目", "binocular"), ("矩阵式", "matrix LED"), ("双腔", "dual-chamber"),
        ("空气悬架", "air suspension"), ("软硬调节", "firmness adjustment"), ("高低调节", "height adjustment"),
        ("腰部调节", "lumbar adjustment"), ("腰部支撑", "lumbar support"), ("侧翼支撑(主动)", "active bolster support"),
        ("侧翼支撑", "bolster support"), ("按摩", "massage"), ("通风", "ventilation"), ("加热", "heating"),
        ("靠背", "backrest"), ("头枕扬声器", "headrest speakers"), ("头枕", "headrest"),
        ("单目", "monocular"), ("第三排", "3rd row"), ("第二排", "2nd row"), ("后排", "rear row"), ("前排", "front row"),
        ("第三", "3rd"), ("第二", "2nd"), ("六区域", "6 zones"), ("五区域", "5 zones"), ("四区域", "4 zones"), ("三区域", "3 zones"),
        ("中大型SUV", "Mid-to-large SUV"), ("紧凑型车", "Compact car"), ("中型SUV", "Mid-size SUV"),
        ("5门6座SUV", "5-door, 6-seat SUV"), ("5门7座SUV", "5-door, 7-seat SUV"), ("6座", "6-seat"), ("7座", "7-seat"),
        ("3挡DHT", "3-speed DHT"), ("三电机", "Triple motor"), ("双电机", "Dual motor"), ("单电机", "Single motor"),
        ("前置四驱", "Front-motor 4WD"), ("四驱", "4WD"), ("矩阵", "matrix"), ("越野", "Off-road"),
        ("双腔", "dual-chamber"), ("千里浩瀚", "Qianli Haohan"), ("征程", "Journey"), ("地平线", "Horizon"),
        ("包含", "Includes"), ("选装", "Optional"), ("标配", "Standard"), ("你好", "Hello"),
        ("大众", "Volkswagen"), ("丰田", "Toyota"), ("本田", "Honda"), ("吉利", "Geely"), ("长安", "Changan"),
        ("矩阵", "Matrix"), (" LED", " LED"),
    ]
    out = s
    for zh_t, en_t in common:
        out = out.replace(zh_t, en_t)
    out = re.sub(r"\d+扬", lambda m: m.group(0).replace("扬", "-speaker"), out)
    # 剩余连续中文替换为可读的字段标签说明（不保留汉字在英文页）
    out = re.sub(r"[\u4e00-\u9fff]+", " ", out)
    out = re.sub(r"\s+", " ", out).replace("( ", "(").replace(" )", ")").strip(" ,:/+&-")
    if not out or out.lower() in ("includes", "optional", "includes:"):
        latin = " ".join(re.findall(r"[A-Za-z0-9.+-]+", zh))
        return f"Optional: {latin}" if "选装" in zh else (latin or f"{label_en(label)} configuration")
    return out[:1].upper() + out[1:]


def label_en(zh: str) -> str:
    zh = str(zh or "").strip()
    if zh in LABELS:
        return LABELS[zh]
    s = zh
    for k, v in TOKENS:
        s = s.replace(k, v)
    # 数值前缀型配置名（如 18英寸低风阻轮毂、10%-70% 闪充时间5分钟）
    s = s.replace("低风阻", " low-drag").replace("四活塞", " 4-piston").replace("通风", " ventilated")
    return re.sub(r"\s+", " ", s).strip()


VALUE_TOKENS = [
    ("前后调节", "Fore/aft"), ("靠背调节", "Backrest"), ("高低调节", "Height"), ("腿托调节", "Leg rest"), ("腰部支撑", "Lumbar"),
    ("电动调节", "Power adjustable"), ("后视镜加热", "Heated mirrors"), ("电动折叠", "Power folding"),
    ("后视镜记忆", "Mirror memory"), ("倒车自动下翻", "Reverse tilt-down"), ("锁车自动折叠", "Auto-fold on lock"),
    ("座椅通风", "ventilated seats"), ("座椅加热", "heated seats"), ("座椅按摩", "seat massage"), ("方向盘加热", "heated steering wheel"),
    ("车门控制", "door control"), ("车窗控制", "window control"), ("车窗", "windows"), ("车辆启动", "remote start"),
    ("充电管理", "charge management"), ("空调控制", "climate control"), ("空调", "climate"),
    ("车况查询/诊断", "vehicle status/diagnostics"), ("车辆定位/寻车", "vehicle location/find car"),
    ("车主服务", "owner services"), ("查找充电桩", "find chargers"), ("加油站", "gas stations"), ("停车场等", "parking, etc."),
    ("预约保养/维修", "service booking"), ("多媒体系统", "media"), ("导航", "navigation"), ("电话", "phone"),
    ("天窗", "sunroof"), ("马力", "hp"), ("英寸", "-in"), ("个", ""), ("色", " colors"), ("喇叭", " speakers"),
    ("米", " m"), ("支持", ""), ("年", " yrs "), ("公里", " km"), ("秒", "s"),
    ("运动", "Sport"), ("经济", "Eco"), ("标准/舒适", "Standard/Comfort"), ("雪地", "Snow"), ("自定义/个性化", "Custom"),
    ("副驾驶位", "front passenger seat"), ("副驾位", "front passenger seat"), ("仅驾驶位", "driver only"), ("主驾驶", "driver seat"), ("主驾位", "driver seat"), ("驾驶位", "driver seat"),
    ("车灯控制", "light control"), ("荣耀车联", "Honor Connect"), ("选装：", "Optional: "), ("HUAWEI华为", "HUAWEI"),
    ("比亚迪", "BYD"), ("宁德时代", "CATL"), ("中创新航", "CALB"), ("国轩高科", "Gotion"), ("弗迪", "FinDreams"),
    ("蜂巢能源", "SVOLT"), ("英伟达", "NVIDIA"), ("百度", "Baidu"), ("龍鹰一号", "Longying-1"), ("色", " colors"),
]


def value_en(zh: str, label: str = "", model_name_en: str | None = None) -> str:
    raw = str(zh or "").strip()
    if not raw:
        return "—"
    if label == "车型名称" and model_name_en:
        return model_name_en
    if label == "厂商指导价(元)":
        m = re.fullmatch(r"([\d.]+)万", raw)
        if m:
            return f"¥{round(float(m.group(1)) * 10000):,}"
    if raw in VALUE_MAP:
        return VALUE_MAP[raw]
    s = raw
    for zh, en in VALUE_TOKENS:
        s = s.replace(zh, en)
    s = re.sub(r"([\d.]+)万/秒", lambda m: f"{float(m.group(1)) * 10:g}M/s", s)
    s = re.sub(r"([\d.]+)万色", lambda m: f"{int(float(m.group(1)) * 10000):,} colors", s)
    s = re.sub(r"([\d.]+)万", lambda m: f"{int(float(m.group(1)) * 10000):,}", s)
    s = re.sub(r"\d+色\b", lambda m: m.group(0).replace("色", " colors"), s)
    s = re.sub(r"(\d+)色", r"\1 colors", s)
    s = re.sub(r"前\s*排\s*(\d+)", r"front row \1", s)
    s = re.sub(r"后\s*排\s*(\d+)", r"rear row \1", s)
    s = s.replace("、", ", ").replace("，", ", ").replace("：", ": ").replace("（", " (").replace("）", ")")
    return re.sub(r"\s+", " ", s).strip(" ,")


def main() -> None:
    catalog = json.loads((WEB / "src/data/site-catalog.json").read_text(encoding="utf-8"))
    cars_doc = json.loads((WEB / "src/data/cars.json").read_text(encoding="utf-8"))
    vp = json.loads((WEB / "src/data/vehicle-params.json").read_text(encoding="utf-8"))
    id_by_trim = {c["trimSlug"]: c["id"] for c in cars_doc["cars"]}

    base_names = {}
    counts: dict[str, int] = {}
    for t in catalog["trims"]:
        se = t["seriesEnglishName"]
        te = t.get("titleEn") or t["semanticSlug"].replace("-", " ").title()
        model_part = se.split(" ", 1)[1] if " " in se else se
        # 去除 titleEn 开头重复的品牌/车系后缀（如 "Seal 06 Seal 06 ..."），品牌英文名统一取 seriesEnglishName
        for prefix in (se + " ", model_part + " "):
            if te.startswith(prefix):
                te = te[len(prefix):]
                break
        name = f"{se} {te}"
        base_names[t["slug"]] = name
        counts[name] = counts.get(name, 0) + 1

    car_names: dict[str, str] = {}
    car_id_names: dict[str, str] = {}
    for t in catalog["trims"]:
        name = base_names[t["slug"]]
        if counts[name] > 1:
            name = f"{name} (¥{int(round(t['p0'] * 10000)):,})"
        car_names[t["slug"]] = name
        if t["slug"] in id_by_trim:
            car_id_names[id_by_trim[t["slug"]]] = name

    trim_by_zh_name: dict[str, list[str]] = {}
    for t in catalog["trims"]:
        trim_by_zh_name.setdefault(t["name"], []).append(car_names[t["slug"]])

    override_path = Path(__file__).resolve().parent / "seeds" / "i18n-en-overrides.json"
    overrides = json.loads(override_path.read_text(encoding="utf-8")) if override_path.exists() else {}
    extra_labels = overrides.get("labels", {})
    extra_values = overrides.get("values", {})
    labels = dict(extra_labels)
    values = {}
    new_labels_added = 0
    new_values_added = 0
    for sheet in vp["params"].values():
        for g in sheet["groups"]:
            for sg in g["subgroups"]:
                for item in sg["items"]:
                    zh_label = item["label"].strip()
                    if zh_label not in labels:
                        labels[zh_label] = label_en(zh_label)
                        if re.search(r"[\u4e00-\u9fff]", labels[zh_label]):
                            labels[zh_label] = auto_label_en(zh_label)
                        new_labels_added += 1
                    zh_val = str(item["value"]).strip()
                    model_en = None
                    if zh_label == "车型名称":
                        matches = trim_by_zh_name.get(zh_val, [])
                        model_en = matches[0] if len(set(matches)) == 1 else " ".join(re.findall(r"[A-Za-z0-9.+-]+", zh_val))
                    if zh_val not in values:
                        v_en = extra_values.get(zh_val) or value_en(zh_val, zh_label, model_en)
                        if re.search(r"[\u4e00-\u9fff]", v_en):
                            v_en = auto_value_en(zh_val, zh_label, model_en)
                        values[zh_val] = v_en
                        new_values_added += 1
    leftovers = [f"{k} -> {v}" for k, v in labels.items() if re.search(r"[\u4e00-\u9fff]", v)]
    leftovers += [f"{k} -> {v}" for k, v in values.items() if re.search(r"[\u4e00-\u9fff]", v)]
    if leftovers:
        raise SystemExit(f"UnTranslated labels/values: {leftovers[:30]} (total {len(leftovers)})")

    out = {
        "meta": {"modelVersion": "v3.7", "currency": "CNY", "note": "Scores and prices are read from the locked release."},
        "dims": DIMS,
        "items": {it["id"]: ITEMS[it["id"]] for it in catalog["items"]},
        "rBands": R_BANDS,
        "priceBands": PRICE_BANDS,
        "energy": ENERGY,
        "specGroups": SPEC_GROUPS,
        "specSubgroups": SPEC_SUBGROUPS,
        "specLabels": labels,
        "specValues": values,
        "carNames": car_names,
        "carIdNames": car_id_names,
    }
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"out": str(OUT), "cars": len(car_names), "labels": len(labels), "values": len(values)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
