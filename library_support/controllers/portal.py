from odoo import http
from odoo.http import request


class SupportPortalController(http.Controller):

    def _has_requester_access(self):
        return request.env.user.has_group('base.group_portal')

    @staticmethod
    def _progress_label(progress):
        if progress <= 0:
            return 'Chưa bắt đầu'
        if progress <= 25:
            return 'Mới bắt đầu'
        if progress <= 75:
            return 'Đang thực hiện'
        if progress < 100:
            return 'Sắp hoàn thành'
        return 'Hoàn thành'

    @http.route(
        '/my/support-requests',
        type='http', auth='user', website=True)
    def my_support_requests(self, **kwargs):
        if not self._has_requester_access():
            return request.not_found()

        partner = request.env.user.partner_id
        tickets = request.env['support.ticket'].search(
            [('requester_id', '=', partner.id)],
            order='create_date desc')
        state_labels = dict(
            request.env['support.ticket']._fields['state'].selection)
        return request.render('library_support.portal_my_support_requests', {
            'tickets': tickets,
            'state_labels': state_labels,
        })

    @http.route(
        ['/my/support-requests/new', '/support/report'],
        type='http', auth='user', methods=['GET', 'POST'], website=True)
    def new_support_request(self, equipment_id=None, **post):
        if not self._has_requester_access():
            return request.not_found()

        equipment_model = request.env['support.equipment']
        issue_type_model = request.env['support.issue.type']
        is_qr_route = request.httprequest.path == '/support/report'
        qr_equipment_id = (
            request.httprequest.args.get('equipment_id')
            if is_qr_route else None)
        qr_equipment = False
        if qr_equipment_id:
            if not qr_equipment_id.isdigit():
                return request.not_found()
            qr_equipment = equipment_model.sudo().search([
                ('id', '=', int(qr_equipment_id)),
                ('active', '=', True),
            ], limit=1)
            if not qr_equipment:
                return request.not_found()
            qr_equipment_id = str(qr_equipment.id)

        prefilled_equipment = False
        if not qr_equipment and equipment_id:
            prefilled_equipment_id = str(equipment_id).strip()
            if prefilled_equipment_id.isdigit():
                prefilled_equipment = equipment_model.sudo().search([
                    ('id', '=', int(prefilled_equipment_id)),
                    ('active', '=', True),
                ], limit=1)

        issue_types = issue_type_model.sudo().search([('active', '=', True)])
        issue_type_options = [
            {
                'id': issue_type.id,
                'label': issue_type.name or '',
            }
            for issue_type in issue_types
        ]
        priorities = [
            ('0', 'Thấp'),
            ('1', 'Trung bình'),
            ('2', 'Cao'),
            ('3', 'Khẩn cấp'),
        ]
        values = {
            'title': '',
            'description': '',
            'equipment_id': qr_equipment_id or '',
            'equipment_code': (
                qr_equipment.code if qr_equipment else
                prefilled_equipment.code if prefilled_equipment else ''),
            'issue_type_id': '',
            'priority': '1',
        }
        errors = []
        form_action = (
            '/support/report?equipment_id=%s' % qr_equipment_id
            if qr_equipment else
            '/support/report' if is_qr_route else
            '/my/support-requests/new')

        if request.httprequest.method == 'POST':
            values.update({
                'title': (post.get('title') or '').strip(),
                'description': (post.get('description') or '').strip(),
                'issue_type_id': (post.get('issue_type_id') or '').strip(),
                'priority': (post.get('priority') or '').strip(),
            })
            if qr_equipment:
                submitted_equipment_id = (
                    request.httprequest.form.get('equipment_id') or '').strip()
                if submitted_equipment_id != qr_equipment_id:
                    errors.append(
                        'Thiết bị phải giữ đúng theo mã QR đã quét.')
                values['equipment_id'] = qr_equipment_id
                equipment = qr_equipment
            else:
                values['equipment_code'] = (
                    post.get('equipment_code') or '').strip()
                equipment = False
                if values['equipment_code']:
                    equipment = equipment_model.sudo().search([
                        ('code', '=', values['equipment_code']),
                        ('active', '=', True),
                    ], limit=1)
                if not equipment:
                    errors.append(
                        'Mã thiết bị không hợp lệ hoặc thiết bị đã ngừng sử dụng. '
                        'Vui lòng kiểm tra mã in dưới QR.')
            if not values['title']:
                errors.append('Vui lòng nhập tiêu đề.')
            if not values['description']:
                errors.append('Vui lòng mô tả sự cố.')

            issue_type = False
            if values['issue_type_id'].isdigit():
                issue_type = issue_type_model.sudo().search([
                    ('id', '=', int(values['issue_type_id'])),
                    ('active', '=', True),
                ], limit=1)
            if not issue_type:
                errors.append('Vui lòng chọn loại sự cố hợp lệ.')

            if values['priority'] not in dict(priorities):
                errors.append('Vui lòng chọn mức ưu tiên hợp lệ.')

            if not errors:
                ticket = request.env['support.ticket'].create({
                    'title': values['title'],
                    'description': values['description'],
                    'requester_id': request.env.user.partner_id.id,
                    'equipment_id': equipment.id,
                    'issue_type_id': issue_type.id,
                    'priority': values['priority'],
                })
                return request.redirect(
                    '/my/support-requests/%s' % ticket.id)

        selected_issue_type_id = (
            int(values['issue_type_id'])
            if values['issue_type_id'].isdigit() else False)
        selected_equipment_label = (
            '%s - %s' % (
                qr_equipment.code or '',
                qr_equipment.name or '')
            if qr_equipment else '')
        return request.render('library_support.portal_support_request_form', {
            'issue_types': issue_type_options,
            'priorities': priorities,
            'values': values,
            'form_action': form_action,
            'equipment_locked': bool(qr_equipment),
            'selected_equipment_label': selected_equipment_label,
            'errors': errors,
            'selected_issue_type_id': selected_issue_type_id,
        })

    @http.route(
        '/my/support-requests/<int:ticket_id>',
        type='http', auth='user', website=True)
    def support_request_detail(self, ticket_id, **kwargs):
        if not self._has_requester_access():
            return request.not_found()

        ticket = request.env['support.ticket'].search([
            ('id', '=', ticket_id),
            ('requester_id', '=', request.env.user.partner_id.id),
        ], limit=1)
        if not ticket:
            return request.not_found()

        state_label = dict(
            ticket._fields['state'].selection).get(ticket.state, ticket.state)
        progress_log_labels = {
            log.id: self._progress_label(log.progress)
            for log in ticket.progress_log_ids
        }
        return request.render('library_support.portal_support_request_detail', {
            'ticket': ticket,
            'state_label': state_label,
            'progress_label': self._progress_label(ticket.progress),
            'progress_log_labels': progress_log_labels,
        })
