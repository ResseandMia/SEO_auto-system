# 🚀 SEO Dashboard 启动指南（新手小白版）

别担心，虽然是代码写的，但运行起来像普通软件一样简单。请跟着我一步步操作。

## 第一步：准备“钥匙” (API Keys)

这个软件需要连接到外部的“大脑”和“数据库”才能工作，你需要去注册几个账号拿到密钥（API Key）。

### 1. 获取 AI 大脑 (OpenRouter)
- **去哪里**：访问 [openrouter.ai](https://openrouter.ai/)
- **做什么**：注册账号 -> 点击头像 -> "Keys" -> "Create Key"
- **得到什么**：一串以 `sk-or-...` 开头的字符。
- **怎么用**：打开项目里的 `.env` 文件，贴在 `OPENROUTER_API_KEY=` 后面。

### 2. 获取搜索能力 (Tavily)
- **去哪里**：访问 [tavily.com](https://tavily.com/)
- **做什么**：注册 -> 首页就能看到 API Key。
- **得到什么**：一串以 `tvly-...` 开头的字符。
- **怎么用**：贴在 `.env` 文件的 `TAVILY_API_KEY=` 后面。

### 3. 获取数据库 (Supabase)
- **去哪里**：访问 [supabase.com](https://supabase.com/)
- **做什么**：
  1. 注册并点击 "New Project"（新项目）。
  2. 给项目起个名（比如 `SEODashboard`），设置一个密码（自己记住）。
  3. 等待几分钟项目创建完成。
  4. 进入项目，点击左下角的 ⚙️ **Project Settings** -> **API**。
- **得到什么**：
  - `Project URL` (网址)
  - `anon public` key (一长串字符)
- **怎么用**：分别贴在 `.env` 文件的 `SUPABASE_URL=` 和 `SUPABASE_ANON_KEY=` 后面。

---

## 第二步：装修数据库 (只做一次)

刚创建的数据库是空的，我们需要把表结构（房间）建好。

1. 在 Supabase 网站左侧菜单点击 **SQL Editor** (有个图标像 `>_`)。
2. 点击 **New query** (新建查询)。
3. 打开你电脑上项目里的 `supabase_schema.sql` 文件，全选复制里面的内容。
4. 粘贴到 Supabase 的编辑框里。
5. 点击右下角的 **Run** (运行) 按钮。
6. 如果看到 "Success"，说明数据库建好了！

---

## 第三步：启动软件

1. **安装依赖** (我会帮你尝试运行)：
   在文件夹里打开终端，输入：`pip install -r requirements.txt`

2. **运行**：
   输入：`python app.py`

3. **打开**：
   看到终端显示 `Running on http://127.0.0.1:5000` 后，打开浏览器访问这个地址。

🎉 恭喜！你的 AI SEO 站群系统已经跑起来了！
