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
    "自动空调": "Automatic climate control", "手动空调": "Manual AC", "高德": "Amap",
}


def label_en(zh: str) -> str:
    if zh in LABELS:
        return LABELS[zh]
    s = zh
    for k, v in TOKENS:
        s = s.replace(k, v)
    # 数值前缀型配置名（如 18英寸低风阻轮毂、10%-70% 闪充时间5分钟）
    s = s.replace("低风阻", " low-drag").replace("四活塞", " 4-piston").replace("通风", " ventilated")
    return re.sub(r"\s+", " ", s).strip()


def value_en(zh: str) -> str:
    if zh in VALUE_MAP:
        return VALUE_MAP[zh]
    if "/" in zh and ("标配" in zh or "—" in zh):
        parts = []
        for part in zh.split("/"):
            p = part.replace("标配", "std").replace("选装", "opt").replace("前", "F:").replace("后", "R:")
            p = p.replace("主", "D:").replace("副", "P:").replace("-", "—")
            parts.append(p)
        return " / ".join(parts)
    return zh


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

    labels = {}
    for sheet in vp["params"].values():
        for g in sheet["groups"]:
            for sg in g["subgroups"]:
                for item in sg["items"]:
                    labels[item["label"]] = label_en(item["label"])
    leftovers = [f"{k} -> {v}" for k, v in labels.items() if re.search(r"[\u4e00-\u9fff]", v)]
    if leftovers:
        raise SystemExit(f"UnTranslated labels: {leftovers}")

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
        "specValues": VALUE_MAP,
        "carNames": car_names,
        "carIdNames": car_id_names,
    }
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"out": str(OUT), "cars": len(car_names), "labels": len(labels)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
