# 部署说明（Cloudflare Pages）

## 线上入口
- 生产主域（长期入口）：https://life-one-day.pages.dev/
- 本次部署预览域：https://6361a34c.life-one-day.pages.dev
- 控制台：Cloudflare Pages 项目 `life-one-day`
- Pages 项目名：`life-one-day`，生产分支：`main`

## 目录结构
- `index.html`：最终单文件产物（内嵌 18 岗 DB_JOBS，无本地静态依赖）
- `deploy/index.html`：上传到 Pages 的部署副本（与根 `index.html` 保持一致）
- `deploy/og.png`：社交分享默认缩略图（1200×630，Open Graph / Twitter Card 抓取用）
- `db/build_jobs.py`：岗位数据源；`db/jobs-db.json`：生成产物；`db/build_html.py`：前端引擎；`db/cities.py`：地名库（地级市以上真实地名 + 县乡泛称，build_jobs 自动引用）；`db/make_og.py`：重绘 og.png 的脚本
- 邀请链接：取站点干净入口（`location.origin+pathname`，file:// 兜底线上主域），文案为邀约口吻；**不**把本局结果编码进 URL。OG 预览图为默认品牌图，静态页不做服务端渲染
- 版本署名：`APP_VERSION=V0.1.0`、`APP_MAKER=老猫出品`（build_html.py 顶部常量）。页面署名在正文**右下角**（`.foot-tag`，wrap 内、勿放进总结弹窗）；分享卡 canvas 落款与「体验结束，请回归现实」同行、置于**右下角**；og.png 底部居中。改版本号需同步改 HTML 静态文本、JS 常量与 make_og.py

## 本地构建（改完数据/引擎后按顺序执行）
```bash
cd <项目根>
python3 db/build_jobs.py      # 数据源 -> jobs-db.json
python3 db/build_html.py      # 引擎内嵌 -> index.html
python3 db/make_og.py         # 仅 og.png 需重绘时执行
cp index.html deploy/index.html
```

## 上传到 Pages
```bash
npx wrangler pages deploy deploy --project-name life-one-day --branch main \
  --commit-message "更新说明"
```
- 纯静态单文件，无需构建步骤；`deploy/` 目录即站点根目录。
- 唯一外网请求是字体 CDN（Noto Sans SC），已带系统字体兜底，CDN 不可用时功能不受影响。

## 登录态
- 凭证保存在：`~/.config/.wrangler/config/default.toml`，后续部署免登录。
- 若 Token 过期，重新设备授权：
  ```bash
  npx wrangler login --device --browser=false
  ```
  按输出打开 `https://dash.cloudflare.com/oauth2/device/verify`，输入验证码批准即可。

## 双端仓库 README 分离（GitHub / Gitee）
- **GitHub**：`README.md` 为英文默认首页；中文版存为 `README.ch.md`，两份开头互挂语言切换链接。
- **Gitee**：`README.md` 为中文首页；`README.ch.md` 同为中文。
- 本地 git 基线以 GitHub 为准（本地 `README.md` 保持英文）。推 Gitee 时另开临时副本，把 `README.md` 替换成中文后单独提交推送，推完删除临时副本，**不要**把本地 `README.md` 改成中文再提交，否则会污染 GitHub 基线。
- 内容同步：改文档先改英文 `README.md`，再把对应改动同步到 `README.ch.md`；两端 `README.ch.md` 内容一致。

## 注意
- `*.pages.dev` 在国内直连可能不稳定；如需国内稳定访问，后续可绑自定义域名（需另购/已有域名，CF 可做免费 DNS 托管）。
- 预览子域（hash 子域）偶发边缘 503 属传播瞬时状态，用主域访问即可。
