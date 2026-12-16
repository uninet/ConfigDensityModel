import type { ThemeConfig } from "antd"

/**
 * antd 主题真源：香槟金双主题（CF-01）→ Ant Design Token 单一映射。
 *
 * 取值全部来自 src/styles/slate/design.css 末尾的「香槟金双主题视觉底座」——
 * 深色（默认）以 design.css 的 html:root 块为准：
 *   - 主色香槟金 #C9A86A / hover #D8BA83 / active #B08F52
 *   - 语义色正 #5FD0A6 / 负 #E28B7E / 警戒 #D8B060，对齐 design.css
 *   - 圆角 12px（原型 --radius，卡片）；控件沿用 4px（原型 --radius-sm）
 *   - motion:false 对齐 index.html data-motion="off"
 *
 * 运行时形态（AppTree 的 ConfigProvider 与预渲染共用同一份）：
 *   - cssVar.key="ink"：作用域类与 scripts/gen-antd-css.mjs 烘焙产物严格一致
 *   - hashed:false：无 hash 类，保证零水合 mismatch
 *   - zeroRuntime:true：运行时零 CSS-in-JS 注入，样式来自静态 antd-ink.css
 *
 * 浅色主题（html[data-theme="light"]）由 design.css 的同名 --color-* 覆盖承载；
 * 当前 app 未挂载使用 antd 的组件（全仓仅本文件 import antd），故运行时/烘焙样式
 * 以深色香槟金为基准，切浅时 shadcn/Slate 类名经 design.css 变量自动换肤。
 *
 * 修改本文件后必须重跑 `npm run gen:antd-css`，否则样式与 token 漂移。
 */
export const antdTheme: ThemeConfig = {
  cssVar: { key: "ink" },
  hashed: false,
  zeroRuntime: true,
  token: {
    // ── 主色（深底香槟金） ────────────────────────────────
    colorPrimary: "#C9A86A",
    colorPrimaryHover: "#D8BA83",
    colorPrimaryActive: "#B08F52",
    colorPrimaryBg: "#302920", // 深底上的金弱底（rgba(201,168,106,.12) 叠 #18181B ≈ #302920）
    colorInfo: "#8FA8D8",
    colorLink: "#C9A86A",
    colorLinkHover: "#D8BA83",
    colorLinkActive: "#B08F52",
    // ── 语义色 ────────────────────────────────────────────
    colorSuccess: "#5FD0A6",
    colorSuccessBg: "#182522",
    colorWarning: "#D8B060",
    colorWarningBg: "#2C2617",
    colorError: "#E28B7E",
    colorErrorBg: "#2E1C18",
    // ── 中性色（深底） ────────────────────────────────────
    colorTextBase: "#F2EFE9",
    colorTextSecondary: "#A19C93",
    colorTextTertiary: "#A19C93",
    colorBgBase: "#18181B",
    colorBgLayout: "#0E0E10",
    colorBgContainer: "#18181B",
    colorBorder: "#3A3A40", // 输入框边
    colorBorderSecondary: "#2C2C30", // 发丝线
    // ── 字体 ──────────────────────────────────────────────
    fontFamily:
      "-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'PingFang SC', 'HarmonyOS Sans SC', 'Noto Sans SC', 'Microsoft YaHei', 'Helvetica Neue', Arial, sans-serif",
    fontSize: 15, // --fs-base 正文
    // ── 形状与尺寸 ────────────────────────────────────────
    borderRadius: 12, // --radius 卡片角
    borderRadiusSM: 4, // --radius-sm 控件
    borderRadiusLG: 12,
    controlHeight: 36,
    // ── 动效 ──────────────────────────────────────────────
    motion: false, // data-motion="off"
  },
}
