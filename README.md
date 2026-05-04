# 🚀 WeChat-AI-Assistant：公众号文章AI助手
> 解决AI配图“假”、AI文章“冷”的痛点，让公众号创作更高效！

## ✨ 核心功能
- 📸 **实时配图**：自动提取文章关键词，从Unsplash抓取高清真实摄影图（告别AI生成图的单调感）
- ✍️ **人情味润色**：将AI写的文章改写成口语化、有温度的内容，目标AI检测率<10%
- 📁 **自动输出**：图片和润色后的文章自动保存到`output`文件夹，直接可用

## 🛠️ 准备工作（3分钟搞定）
### 1. 安装Python
确保电脑安装了Python 3.8+，下载地址：https://www.python.org/downloads/

### 2. 获取API密钥（必做）
| 密钥类型         | 获取地址                                                                 | 用途                     |
|------------------|--------------------------------------------------------------------------|--------------------------|
| OpenAI API Key   | https://platform.openai.com/api-keys                                     | 关键词提取+文章润色      |
| Unsplash Access Key | https://unsplash.com/developers -> 注册账号 -> 创建App -> 复制Client ID | 下载高清配图             |

### 3. 配置密钥
1. 复制项目中的 `.env.example` 文件，重命名为 `.env`
2. 打开 `.env`，将获取到的密钥填入对应位置（不要删引号）

## 🚀 快速开始（小白也会）
### 第一步：下载项目
点击GitHub页面右上角的 **Code** -> **Download ZIP**，解压到电脑任意文件夹

### 第二步：安装依赖
1. 打开电脑的“命令提示符”（Windows）或“终端”（Mac）
2. 进入项目文件夹（例如：`cd 你解压的文件夹路径/wechat-ai-assistant`）
3. 运行命令：`pip install -r requirements.txt`（等待安装完成）

### 第三步：运行项目
1. 在命令行中运行：`python main.py`
2. 按照提示粘贴你的公众号文章内容，按回车
3. 等待处理完成，结果会保存在 `output` 文件夹中

## 📁 输出结果说明
- `output/images/`：存放自动下载的配图（按关键词命名）
- `output/润色后文章.txt`：人情味润色后的文章，可直接复制到公众号编辑器

## ❗ 注意事项
1. 不要将 `.env` 文件上传到GitHub（已在 `.gitignore` 中排除，放心使用）
2. 免费版OpenAI API有调用限额，建议用gpt-3.5-turbo模型（成本低）
3. Unsplash API每小时免费请求限额为50次，足够日常使用

## 📞 问题反馈
如果遇到报错，可在GitHub Issues中留言，我会尽快回复！
