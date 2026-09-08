import json
from pathlib import Path


class TemplateService:
    """模板服务：加载/渲染 HTML 模板"""

    _templates: dict = {}  # 内置模板缓存

    @staticmethod
    def get_default_templates() -> list[dict]:
        """返回所有内置模板"""
        return [
            {
                "id": 1,
                "name": "简洁通知",
                "description": "适合校内通知、公告，蓝白配色",
                "html": """<div style="max-width:600px;margin:0 auto;font-family:'微软雅黑',sans-serif;padding:20px;background:#fff">
    <div style="text-align:center;padding:20px 0;border-bottom:2px solid #1a73e8;margin-bottom:20px">
        <h1 style="color:#1a73e8;font-size:22px;margin:0">{title}</h1>
        <p style="color:#666;font-size:13px;margin:8px 0 0">{date}</p>
    </div>
    <div style="line-height:1.8;font-size:15px;color:#333;padding:10px 0">
        {content}
    </div>
    <div style="margin-top:30px;padding-top:15px;border-top:1px solid #e0e0e0;text-align:center;color:#999;font-size:12px">
        <p>{footer}</p>
    </div>
</div>""",
            },
            {
                "id": 2,
                "name": "活动宣传",
                "description": "适合校园活动、比赛宣传，红橙暖色",
                "html": """<div style="max-width:600px;margin:0 auto;font-family:'微软雅黑',sans-serif;background:linear-gradient(135deg,#fff5f5,#fff);padding:20px">
    <div style="text-align:center;padding:30px 20px;background:linear-gradient(135deg,#e84343,#d63031);border-radius:12px;color:#fff;margin-bottom:20px">
        <h1 style="font-size:24px;margin:0 0 8px">{title}</h1>
        <p style="font-size:14px;opacity:0.9;margin:0">{date}</p>
    </div>
    <div style="background:#fff;border-radius:8px;padding:20px;line-height:1.8;font-size:15px;color:#333">
        {content}
    </div>
    <div style="margin-top:20px;text-align:center;color:#999;font-size:12px">{footer}</div>
</div>""",
            },
            {
                "id": 3,
                "name": "节日问候",
                "description": "节日祝福、纪念日，暖色典雅",
                "html": """<div style="max-width:600px;margin:0 auto;font-family:'微软雅黑',sans-serif;background:#fafafa;padding:20px">
    <div style="text-align:center;padding:20px">
        <div style="font-size:48px;margin-bottom:10px">{emoji}</div>
        <h1 style="color:#2d3436;font-size:22px;margin:0">{title}</h1>
    </div>
    <div style="background:#fff;border-radius:12px;padding:25px;box-shadow:0 2px 8px rgba(0,0,0,0.06);line-height:1.8;font-size:15px;color:#333">
        {content}
    </div>
    <div style="margin-top:20px;text-align:center;color:#999;font-size:12px">{footer}</div>
</div>""",
            },
        ]

    @staticmethod
    def render(template_id: int, variables: dict) -> str:
        """渲染模板：将占位符替换为实际内容"""
        templates = TemplateService.get_default_templates()
        tmpl = next((t for t in templates if t["id"] == template_id), templates[0])

        html = tmpl["html"]
        placeholders = {"{title}", "{content}", "{date}", "{footer}", "{emoji}"}

        for key in placeholders:
            var_name = key.strip("{}")
            value = variables.get(var_name, "")
            html = html.replace(key, str(value))

        return html
