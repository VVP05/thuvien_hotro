import io

import qrcode

from odoo import models, fields, api
from odoo.tools import BinaryBytes
from odoo.exceptions import ValidationError


class SupportEquipment(models.Model):
    _name = 'support.equipment'
    _description = 'Thiết bị thư viện'
    _order = 'code'

    code = fields.Char('Mã thiết bị', required=True)
    name = fields.Char('Tên thiết bị', required=True)
    location = fields.Char('Vị trí')
    active = fields.Boolean('Đang sử dụng', default=True)
    report_url = fields.Char(
        'Đường dẫn báo sự cố', compute='_compute_report_qr',
        help='Đường dẫn lấy từ tham số web.base.url; hãy dùng địa chỉ truy cập được từ thiết bị quét QR.')
    qr_code = fields.Binary(
        'Mã QR báo sự cố', compute='_compute_report_qr', attachment=False)

    def _compute_report_qr(self):
        base_url = self.env['ir.config_parameter'].sudo().get_str(
            'web.base.url')
        for rec in self:
            if not rec.id or not base_url:
                rec.report_url = False
                rec.qr_code = False
                continue
            rec.report_url = '%s/support/report?equipment_id=%s' % (
                base_url.rstrip('/'), rec.id)
            image = io.BytesIO()
            qrcode.make(rec.report_url.encode('utf-8')).save(
                image, format='PNG')
            rec.qr_code = BinaryBytes(image.getvalue())

    @api.constrains('code')
    def _check_code_unique(self):
        for rec in self:
            if self.with_context(active_test=False).search_count(
                    [('code', '=', rec.code), ('id', '!=', rec.id)]):
                raise ValidationError('Mã thiết bị đã tồn tại: %s' % rec.code)

    def name_get(self):
        return [(r.id, '[%s] %s' % (r.code, r.name)) for r in self]