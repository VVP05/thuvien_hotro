from odoo import models, fields


class SupportIssueType(models.Model):
    _name = 'support.issue.type'
    _description = 'Loại sự cố'

    name = fields.Char('Loại sự cố', required=True)
    active = fields.Boolean('Đang sử dụng', default=True)