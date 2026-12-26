# PlayGo 前端组件和样式约定

[界面生命周期](ui.md) · [交付验证](delivery.md)

## 先判断交互含义

| 场景 | 写法 | 使用边界 |
| --- | --- | --- |
| 普通命令、取消、关闭 | `UiButton` | 使用动词，保持可键盘激活。取消和安全返回可以作为默认焦点 |
| 提交、继续、安全返回 | `variant="primary"` | 同一组聚焦主要选择，配合上下文判断是否可用 |
| 认输、放弃 | `variant="danger"` | 明确写出动作，保留确认步骤。对话框打开时聚焦安全选项 |
| 推荐、形势 | `variant="toggle"` 和 `:pressed` | 绑定真实布尔值。开关分别控制，两者可以同时开启 |
| 路数、用时、贴目、棋风、执色 | `variant="choice"` 和 `:pressed` | 父容器用带名称的 `role="group"`。同一组只选一个，样式和读屏状态取同一值 |
| 前后手、图标动作 | `variant="nav"` 或 `variant="icon"` | 给出明确的可访问名称，纯装饰图标由 `Icon` 隐藏。当前屏幕另用 `aria-current="page"` 表达 |
| 棋谱行、棋具画布选项、候选行、棋盘缩放 | 领域组件 | 保留内容结构、布局和高频指针处理，遵循共享焦点与原生禁用规则 |

组件只输出一个 `type="button"` 的原生按钮，透传 `id`、`disabled`、`title`、`aria-*`、`data-*` 等属性。`click` 传出原始鼠标事件，确认操作仍需检查当前会话、重复提交和窗口有效性。需要恢复焦点时使用组件公开的 `focus()`，测量或核对归属可读取 `element`。

```vue
<UiButton
  id="rv-hint"
  variant="toggle"
  :pressed="model.hints"
  :disabled="model.disabled"
  @click="actions.hints"
>
  <Icon name="hint" />{{ t("play.hint_toggle") }}
</UiButton>
```

## 样式入口

1. `frontend/src/styles/tokens.css` 定义表面、文字、强调和危险色，统一字号、控件高度、间距、圆角、字重和焦点。常规按钮基准高度 40 CSS 像素，紧凑窗口由布局层调整。
2. `styles/controls.css` 消费变量，统一原生控件、文字层次、按钮、选择组及键盘反馈。焦点用轮廓，系统强制颜色下选中项增加下划线，危险按钮使用虚线边框。禁用使用原生 `disabled`。棋盘缩放在强制颜色下使用系统滑杆，回归时比较首尾两档的轨道内部截图。
3. `style.css` 首先引入前两份文件。`layout.css`、`review.css`、`practice.css`、`kit.css`、`board-scale.css` 处理各屏尺寸、密度、深浅背景和断点。棋盘、棋子、AI 标记和图表使用独立的 Canvas 绘制参数。
4. 跨页面复用的视觉语义优先在基础层定义，专题样式只补局部约束。按钮说明与错误使用两份词典中的同一键，外部文本通过模板插值显示。

## 验证

在 `frontend/` 运行 `npm test` 核对源码边界，`npm run test:recovery` 使用临时服务。`component_styles` 在 1366×768 和 320×700 下逐一检查中英文、强制颜色、键盘操作、选中与危险样式，以及棋盘和工具栏位置。常规回归另覆盖多尺寸复盘、点目、试下、双盘、缩放与保护窗。

手工复核可在 Windows 对比度主题下用 Tab、空格、Enter 和 Esc 完成一次开局设置、取消认输和复盘切换。确认焦点在当前可操作的界面中，控件名称、状态与棋盘实际显示一致。浏览器模拟不能证明所有实体读屏器或 Windows 主题都表现一致。
