# HTML 分步演示与跳转

自建静态页面时，可以把 [presenter.js](../assets/presenter.js) 内联到正文末尾，或将它复制到交付目录并使用相对路径。无外部依赖。脚本只负责播放与导航，版式和有信息含量的动画由内容决定。

下面是行为示例，实际制作时请为主题设计图示、布局和控制栏。

```html
<section data-slide-id="base">
  <h1>两个班的均分能直接相加再除以二吗？</h1>
  <p>A 班 3 人，均分 80。B 班 1 人，均分 100。</p>
  <p data-step="1" data-ltp-reveal>总分为 3 × 80 + 1 × 100 = 340。</p>
  <p data-step="2" data-ltp-reveal>四份作业的平均分为 340 ÷ 4 = 85。</p>
  <button data-goto="proof" data-at="1">看分母的推导</button>
</section>
<section data-slide-id="proof" hidden>
  <h2>为什么要按人数加权？</h2>
  <p data-step="0" data-until="0">每人交一份作业。</p>
  <p data-step="1">四份作业等权。A 班占 3/4，B 班占 1/4。</p>
  <button data-nav="back">返回刚才的步骤</button>
</section>
<nav aria-label="演示控制">
  <button data-nav="index">目录</button>
  <button data-nav="prev">上一步</button>
  <output data-progress></output>
  <button data-nav="next">下一步</button>
  <button data-nav="reset">重播本页</button>
  <button data-nav="back">返回</button>
</nav>
<script src="presenter.js"></script>
```

- 每个 `data-slide-id` 唯一，以英文字母开头，其后可用字母、数字、下划线、连字符。只标逻辑页。目录使用 `data-title` 或第一个标题。导航放在页面容器外，不能遮住正文。自定义全屏时让目录对话框也处于全屏元素之内。
- 每页从 0 开始。`data-step` 表示首次显示，`data-until` 表示最后一次显示，后续隐藏时保留布局空间。同一步的操作共用序号，连续编号。要在同一位置切换多幅状态图，用网格把各图放在同一个单元格内，或按当前页 `data-now` 改变同一幅 SVG 中行、列和结果的高亮。避免重复整张图的淡入淡出。
- 按右箭头或空格前进，左箭头退回上个状态。PageDown 和 PageUp 跨整页。R 回到本页第 0 步，O 打开目录，Esc 关闭。目录或按钮跳转后用 B 返回来源页和原步骤，支持多层跳转。按钮用 `data-goto` 指向页 ID，`data-at` 可选。示例深链接为 `#proof/1`。
- 用 JS 绘图时，在引入播放器前监听 `document` 的 `ltp:change` 事件，按 `event.detail` 中的 `id`、`step` 和 `slide` 直接计算画面。退回、跨页和重新打开深链接时，要得到相同状态。自定义动画应支持减少动态效果的系统偏好。
- 在讲稿中说明点击后具体看哪里。演示前实际走一遍“前进两步 → 跳到推导 → 返回原步 → 退一步 → 重播”，检查目录、尾页、缩放和断网打开。目标 ID 或跳转步骤无效会抛出错误，交付前处理控制台报错。
