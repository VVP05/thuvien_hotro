from odoo import models, fields, api
from odoo.exceptions import UserError, ValidationError


class SupportTicket(models.Model):
    _name = 'support.ticket'
    _description = 'Yêu cầu hỗ trợ thiết bị'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'create_date desc'

    name = fields.Char('Mã yêu cầu', readonly=True, copy=False, default='New')
    title = fields.Char('Tiêu đề', required=True, tracking=True)
    description = fields.Text('Mô tả sự cố', required=True)
    requester_id = fields.Many2one(
        'res.partner', 'Người gửi', required=True, tracking=True,
        default=lambda self: self.env.user.partner_id)
    equipment_id = fields.Many2one(
        'support.equipment', 'Thiết bị', required=True, tracking=True)
    issue_type_id = fields.Many2one(
        'support.issue.type', 'Loại sự cố', required=True, tracking=True)
    priority = fields.Selection([
        ('0', 'Thấp'), ('1', 'Trung bình'), ('2', 'Cao'), ('3', 'Khẩn cấp'),
    ], 'Mức ưu tiên', required=True, default='1', tracking=True)
    assignee_id = fields.Many2one(
        'res.users', 'NV kỹ thuật', tracking=True, copy=False,
        domain=lambda self: [
            ('active', '=', True),
            ('share', '=', False),
            ('group_ids', 'in', self.env.ref(
                'library_support.group_support_technician').id),
            ('group_ids', 'not in', self.env.ref(
                'library_support.group_support_manager').id),
        ])
    state = fields.Selection([
        ('new', 'Mới'),
        ('received', 'Đã tiếp nhận'),
        ('rejected', 'Đã từ chối'),
        ('assigned', 'Đã phân công'),
        ('assignment_declined', 'Kỹ thuật viên chưa sẵn sàng'),
        ('accepted', 'Kỹ thuật viên đã nhận việc'),
        ('in_progress', 'Đang xử lý'),
        ('problem', 'Gặp vấn đề'),
        ('done', 'Đã xử lý'),
        ('closed', 'Đã đóng'),
    ], 'Trạng thái', default='new', required=True, tracking=True, copy=False)

    received_by_id = fields.Many2one('res.users', 'Người tiếp nhận', readonly=True, copy=False)

    received_at = fields.Datetime('Thời điểm tiếp nhận', readonly=True, copy=False)
    assigned_at = fields.Datetime('Thời điểm phân công', readonly=True, copy=False)
    started_at = fields.Datetime('Thời điểm bắt đầu xử lý', readonly=True, copy=False)
    completed_at = fields.Datetime('Thời điểm hoàn thành', readonly=True, copy=False)
    closed_at = fields.Datetime('Thời điểm đóng', readonly=True, copy=False)

    diagnosis = fields.Text('Chẩn đoán')
    cause = fields.Text('Nguyên nhân')
    solution = fields.Text('Giải pháp')
    result = fields.Text('Kết quả xử lý')
    assignment_decline_reason = fields.Text(
        'Lý do chưa sẵn sàng', copy=False)
    assignment_declined_by_id = fields.Many2one(
        'res.users', 'Kỹ thuật viên báo chưa sẵn sàng',
        readonly=True, copy=False)
    reassignment_assignee_id = fields.Many2one(
        'res.users', 'Nhân viên kỹ thuật mới', copy=False,
        domain=lambda self: [
            ('active', '=', True),
            ('share', '=', False),
            ('group_ids', 'in', self.env.ref(
                'library_support.group_support_technician').id),
            ('group_ids', 'not in', self.env.ref(
                'library_support.group_support_manager').id),
        ])
    technician_suggestion = fields.Text(
        'Gợi ý nhân viên kỹ thuật', compute='_compute_technician_suggestion')
    assignment_log_ids = fields.One2many(
        'support.ticket.assignment.log', 'ticket_id', 'Lịch sử phân công')
    progress = fields.Integer('Tiến độ (%)', default=0, tracking=True)
    rejection_reason = fields.Text('Lý do từ chối')
    reassignment_reason = fields.Text('Lý do phản công')
    progress_note = fields.Text('Ghi chú cập nhật tiến độ')
    progress_log_ids = fields.One2many(
        'support.ticket.progress', 'ticket_id', 'Lịch sử tiến độ')
    escalation_status = fields.Selection([
        ('not_requested', 'Chưa yêu cầu hỗ trợ'),
        ('requested', 'Đang chờ hỗ trợ'),
        ('resolved', 'Đã có hỗ trợ'),
    ], 'Trạng thái hỗ trợ nâng cấp', default='not_requested', copy=False)
    escalated_to_id = fields.Many2one(
        'res.users', 'Quản lý nhận yêu cầu hỗ trợ',
        domain=lambda self: [
            ('group_ids', 'in', self.env.ref(
                'library_support.group_support_manager').id),
        ])
    escalation_reason = fields.Text('Nội dung xin hỗ trợ')
    escalation_result = fields.Text('Kết quả hỗ trợ nâng cấp')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('state', 'new') != 'new':
                raise UserError('Yêu cầu mới phải bắt đầu ở trạng thái Mới.')
            if vals.get('name', 'New') == 'New':
                vals['name'] = (
                    self.env['ir.sequence'].sudo().next_by_code('support.ticket')
                    or 'New')
        tickets = super().create(vals_list)
        for ticket in tickets:
            ticket._notify_support_managers(
                'Có yêu cầu hỗ trợ mới %s: %s.' %
                (ticket.name, ticket.title))
        return tickets

    @api.depends('state')
    def _compute_technician_suggestion(self):
        technician_group = self.env.ref(
            'library_support.group_support_technician')
        manager_group = self.env.ref(
            'library_support.group_support_manager')
        technicians = self.env['res.users'].search([
            ('active', '=', True),
            ('share', '=', False),
            ('group_ids', 'in', technician_group.id),
            ('group_ids', 'not in', manager_group.id),
        ])
        open_states = ('assigned', 'accepted', 'in_progress', 'problem')
        workload = {
            technician.id: self.env['support.ticket'].search_count([
                ('assignee_id', '=', technician.id),
                ('state', 'in', open_states),
            ])
            for technician in technicians
        }
        ranked_technicians = sorted(
            technicians,
            key=lambda technician: (
                workload[technician.id], technician.name or ''))
        suggestion = '\n'.join(
            '%s (%s phiếu đang mở)' % (
                technician.name, workload[technician.id])
            for technician in ranked_technicians[:5])
        for ticket in self:
            ticket.technician_suggestion = (
                'Gợi ý theo số phiếu đang mở:\n%s' % suggestion
                if suggestion else
                'Hiện không có nhân viên kỹ thuật phù hợp.')

    def _write_workflow(self, vals):
        return super().write(vals)

    def _check_assigned_technician(self):
        technician_group = self.env.ref(
            'library_support.group_support_technician')
        if (
                technician_group not in self.env.user.group_ids
                or self.env.user.has_group(
                    'library_support.group_support_manager')):
            raise UserError(
                'Chỉ nhân viên kỹ thuật được phân công mới được cập nhật xử lý.')
        if any(ticket.assignee_id != self.env.user for ticket in self):
            raise UserError(
                'Chỉ nhân viên kỹ thuật được phân công mới được cập nhật xử lý.')

    def write(self, vals):
        if 'state' in vals:
            raise UserError(
                'Không thể đổi trạng thái trực tiếp. '
                'Vui lòng dùng nút thao tác theo quy trình.')
        if 'assignee_id' in vals:
            if not self.env.user.has_group(
                    'library_support.group_support_manager'):
                raise UserError('Chỉ quản lý mới được phân công nhân viên kỹ thuật.')
            if any(
                    ticket.state not in ('received', 'assignment_declined')
                    and not (
                        ticket.state == 'problem' and not ticket.assignee_id)
                    for ticket in self):
                raise UserError(
                    'Không thể sửa trực tiếp NV kỹ thuật sau khi phân công. '
                    'Hãy dùng nút Đổi người phụ trách.')

        request_fields = {
            'title', 'description', 'requester_id', 'equipment_id',
            'issue_type_id', 'priority',
        }
        changed_request_fields = request_fields.intersection(vals)
        for field_name in changed_request_fields:
            field = self._fields[field_name]
            value = vals[field_name]
            if field.type == 'many2one' and hasattr(value, 'id'):
                value = value.id
            current_values = (
                (record[field_name].id if field.type == 'many2one'
                 else record[field_name])
                for record in self
            )
            if any(current_value != value for current_value in current_values):
                raise UserError(
                    'Thông tin yêu cầu ban đầu do người gửi cung cấp, '
                    'không thể chỉnh sửa.')

        processing_fields = {
            'diagnosis', 'cause', 'solution', 'result', 'progress',
            'progress_note',
        }
        if processing_fields.intersection(vals):
            self._check_assigned_technician()
            if any(ticket.state != 'in_progress' for ticket in self):
                raise UserError(
                    'Chỉ có thể cập nhật xử lý khi yêu cầu đang được xử lý.')
        if 'assignment_decline_reason' in vals:
            is_manager = self.env.user.has_group(
                'library_support.group_support_manager')
            if vals['assignment_decline_reason']:
                self._check_assigned_technician()
                if any(ticket.state != 'assigned' for ticket in self):
                    raise UserError(
                        'Chỉ có thể nhập lý do khi yêu cầu đang chờ kỹ thuật viên xác nhận.')
            elif not is_manager:
                self._check_assigned_technician()
                if any(ticket.state != 'assigned' for ticket in self):
                    raise UserError(
                        'Chỉ có thể sửa phản hồi khi yêu cầu đang được phân công.')
            elif any(ticket.state != 'assignment_declined' for ticket in self):
                raise UserError(
                    'Chỉ có thể xóa lý do từ chối phân công khi điều phối lại.')
        if {'escalated_to_id', 'escalation_reason'}.intersection(vals):
            self._check_assigned_technician()
            if any(
                    ticket.state != 'problem'
                    or ticket.escalation_status != 'not_requested'
                    for ticket in self):
                raise UserError(
                    'Chỉ có thể chuẩn bị yêu cầu hỗ trợ khi phiếu đang gặp vấn đề.')
            if 'escalated_to_id' in vals and vals['escalated_to_id']:
                manager_group = self.env.ref(
                    'library_support.group_support_manager')
                manager = self.env['res.users'].sudo().browse(
                    vals['escalated_to_id'])
                if (
                        not manager.exists()
                        or not manager.active
                        or manager_group not in manager.group_ids):
                    raise UserError(
                        'Người nhận yêu cầu hỗ trợ phải là quản lý đang hoạt động.')
        if 'escalation_result' in vals:
            if not self.env.user.has_group(
                    'library_support.group_support_manager'):
                raise UserError('Chỉ quản lý mới được ghi kết quả hỗ trợ.')
            if any(
                    ticket.state != 'problem'
                    or ticket.escalation_status != 'requested'
                    or ticket.escalated_to_id != self.env.user
                    for ticket in self):
                raise UserError(
                    'Chỉ quản lý được chỉ định mới có thể ghi kết quả hỗ trợ đang chờ.')
        return super().write(vals)

    @api.constrains('progress')
    def _check_progress(self):
        for rec in self:
            if not 0 <= rec.progress <= 100:
                raise ValidationError('Tiến độ phải từ 0 đến 100.')

    # ---- Luồng trạng thái ----
    def action_receive(self):
        if not self.env.user.has_group('library_support.group_support_manager'):
            raise UserError('Chỉ quản lý mới được tiếp nhận yêu cầu.')
        for rec in self:
            if rec.state != 'new':
                raise UserError('Chỉ có thể tiếp nhận yêu cầu ở trạng thái Mới.')
        self._write_workflow({
            'state': 'received',
            'received_by_id': self.env.user.id,
            'received_at': fields.Datetime.now(),
        })
        for rec in self:
            rec.message_post(
                body='Yêu cầu đã được tiếp nhận.',
                partner_ids=[rec.requester_id.id])

    def action_reject(self):
        if not self.env.user.has_group('library_support.group_support_manager'):
            raise UserError('Chỉ quản lý mới được từ chối yêu cầu.')
        for rec in self:
            if rec.state not in ('new', 'received'):
                raise UserError(
                    'Chỉ có thể từ chối yêu cầu mới hoặc đã tiếp nhận.')
            if not rec.rejection_reason:
                raise UserError('Vui lòng nhập lý do từ chối trước.')
        self._write_workflow({'state': 'rejected'})
        for rec in self:
            rec.message_post(
                body='Yêu cầu đã bị từ chối. Lý do: %s' %
                rec.rejection_reason,
                partner_ids=[rec.requester_id.id])

    def action_assign(self):
        if not self.env.user.has_group('library_support.group_support_manager'):
            raise UserError('Chỉ quản lý mới được phân công nhân viên kỹ thuật.')
        for rec in self:
            if rec.state not in ('received', 'problem', 'assignment_declined'):
                raise UserError(
                    'Chỉ có thể phân công yêu cầu đã tiếp nhận, gặp vấn đề '
                    'hoặc bị kỹ thuật viên từ chối.')
            if not rec.assignee_id:
                raise UserError('Vui lòng chọn NV kỹ thuật trước khi phân công.')
            technician_group = self.env.ref(
                'library_support.group_support_technician')
            if (
                    rec.assignee_id.share
                    or technician_group not in rec.assignee_id.group_ids
                    or rec.assignee_id.has_group(
                        'library_support.group_support_manager')):
                raise UserError('Người được phân công phải là nhân viên kỹ thuật nội bộ.')
            if (rec.state == 'assignment_declined'
                    and rec.assignee_id == rec.assignment_declined_by_id):
                raise UserError(
                    'Vui lòng chọn nhân viên kỹ thuật khác với người đã báo chưa sẵn sàng.')
        for rec in self:
            previous_assignee = (
                rec.assignment_declined_by_id
                if rec.state == 'assignment_declined' else False)
            values = {
                'state': 'assigned',
                'assigned_at': fields.Datetime.now(),
                'started_at': False,
            }
            if rec.state == 'assignment_declined':
                values['assignment_decline_reason'] = False
                values['assignment_declined_by_id'] = False
            rec._write_workflow(values)
            rec.env['support.ticket.assignment.log'].sudo().create({
                'ticket_id': rec.id,
                'event': 'assigned',
                'previous_assignee_id': (
                    previous_assignee.id if previous_assignee else False),
                'new_assignee_id': rec.assignee_id.id,
                'user_id': self.env.user.id,
                'reason': (
                    'Phân công lại sau khi nhân viên báo chưa sẵn sàng.'
                    if previous_assignee else ''),
            })
            rec.message_post(
                body='Yêu cầu %s đã được phân công cho bạn.' % rec.name,
                partner_ids=[rec.assignee_id.partner_id.id])

    def _notify_support_managers(self, body):
        manager_group = self.env.ref('library_support.group_support_manager')
        manager_partner_ids = self.env['res.users'].sudo().search([
            ('group_ids', 'in', manager_group.id),
            ('active', '=', True),
        ]).mapped('partner_id').ids
        self.sudo().message_post(
            body=body,
            partner_ids=manager_partner_ids,
            author_id=self.env.user.partner_id.id)

    def action_accept_assignment(self):
        for rec in self:
            if rec.state != 'assigned':
                raise UserError(
                    'Chỉ có thể xác nhận yêu cầu đang chờ kỹ thuật viên nhận việc.')
        self._check_assigned_technician()
        self._write_workflow({
            'state': 'accepted',
            'assignment_decline_reason': False,
        })
        for rec in self:
            rec._notify_support_managers(
                'Nhân viên kỹ thuật %s đã xác nhận nhận việc.' %
                self.env.user.name)

    def action_decline_assignment(self):
        for rec in self:
            if rec.state != 'assigned':
                raise UserError(
                    'Chỉ có thể báo chưa sẵn sàng với yêu cầu đang được phân công.')
            if not (rec.assignment_decline_reason or '').strip():
                raise UserError('Vui lòng nhập lý do chưa sẵn sàng.')
        self._check_assigned_technician()
        for rec in self:
            reason = rec.assignment_decline_reason.strip()
            previous_assignee = rec.assignee_id
            rec._write_workflow({
                'assignment_decline_reason': reason,
                'assignment_declined_by_id': self.env.user.id,
                'state': 'assignment_declined',
            })
            rec.env['support.ticket.assignment.log'].sudo().create({
                'ticket_id': rec.id,
                'event': 'declined',
                'previous_assignee_id': previous_assignee.id,
                'user_id': self.env.user.id,
                'reason': reason,
            })
            rec._notify_support_managers(
                'Nhân viên kỹ thuật %s chưa thể nhận việc. Lý do: %s' %
                (self.env.user.name, reason))

    def action_start(self):
        for rec in self:
            if rec.state != 'accepted':
                raise UserError(
                    'Vui lòng xác nhận nhận việc trước khi bắt đầu xử lý.')
        self._check_assigned_technician()
        self._write_workflow({
            'state': 'in_progress',
            'started_at': fields.Datetime.now(),
        })

    def action_problem(self):
        for rec in self:
            if rec.state != 'in_progress':
                raise UserError('Chỉ có thể báo vấn đề khi đang xử lý.')
        self._check_assigned_technician()
        self._write_workflow({'state': 'problem'})
        for rec in self:
            rec._notify_support_managers(
                'Yêu cầu %s đang gặp vấn đề; vui lòng xem xét.' % rec.name)

    def action_resume(self):
        if not self.env.user.has_group('library_support.group_support_manager'):
            raise UserError('Chỉ quản lý mới được cho phép tiếp tục xử lý.')
        for rec in self:
            if rec.state != 'problem':
                raise UserError('Chỉ có thể tiếp tục yêu cầu đang gặp vấn đề.')
            if not rec.assignee_id:
                raise UserError(
                    'Cần phân công nhân viên kỹ thuật trước khi tiếp tục xử lý.')
            if rec.escalation_status == 'requested':
                raise UserError(
                    'Vui lòng ghi nhận kết quả yêu cầu hỗ trợ trước khi tiếp tục.')
        self._write_workflow({'state': 'in_progress'})
        for rec in self:
            rec.message_post(
                body='Quản lý %s đã cho phép tiếp tục xử lý yêu cầu %s.' %
                (self.env.user.name, rec.name),
                partner_ids=[rec.assignee_id.partner_id.id])

    def action_done(self):
        for rec in self:
            if rec.state != 'in_progress':
                raise UserError('Chỉ có thể hoàn thành yêu cầu đang xử lý.')
            if not rec.result:
                raise UserError('Vui lòng nhập kết quả xử lý trước khi hoàn thành.')
        self._check_assigned_technician()
        self._write_workflow({
            'state': 'done',
            'progress': 100,
            'completed_at': fields.Datetime.now(),
        })
        for rec in self:
            rec.message_post(
                body='Yêu cầu %s đã được xử lý xong và chờ quản lý xác minh.' %
                rec.name,
                partner_ids=[
                    rec.requester_id.id,
                    *self.env['res.users'].sudo().search([
                        ('group_ids', 'in', self.env.ref(
                            'library_support.group_support_manager').id),
                        ('active', '=', True),
                    ]).mapped('partner_id').ids,
                ])

    def action_close(self):
        if not self.env.user.has_group('library_support.group_support_manager'):
            raise UserError('Chỉ quản lý mới được xác minh và đóng yêu cầu.')
        for rec in self:
            if rec.state != 'done':
                raise UserError('Chỉ có thể đóng yêu cầu đã xử lý xong.')
        self._write_workflow({
            'state': 'closed',
            'closed_at': fields.Datetime.now(),
        })
        for rec in self:
            rec.message_post(
                body='Yêu cầu %s đã được quản lý xác minh và đóng.' % rec.name,
                partner_ids=[rec.requester_id.id])

    def action_reassign(self):
        if not self.env.user.has_group('library_support.group_support_manager'):
            raise UserError('Chỉ quản lý mới được đổi người phụ trách.')
        technician_group = self.env.ref(
            'library_support.group_support_technician')
        for rec in self:
            if rec.state not in ('assigned', 'problem', 'in_progress'):
                raise UserError('Không thể phản công ở trạng thái hiện tại.')
            if (
                    rec.state == 'problem'
                    and rec.escalation_status == 'requested'):
                raise UserError(
                    'Vui lòng xử lý yêu cầu hỗ trợ đang chờ trước khi đổi người phụ trách.')
            new_assignee = rec.reassignment_assignee_id
            if not new_assignee:
                raise UserError('Vui lòng chọn nhân viên kỹ thuật mới.')
            if new_assignee == rec.assignee_id:
                raise UserError(
                    'Nhân viên kỹ thuật mới phải khác người đang phụ trách.')
            if (
                    new_assignee.share
                    or technician_group not in new_assignee.group_ids
                    or new_assignee.has_group(
                        'library_support.group_support_manager')):
                raise UserError(
                    'Người được phân công phải là nhân viên kỹ thuật nội bộ.')
            if not (rec.reassignment_reason or '').strip():
                raise UserError('Vui lòng nhập lý do phản công.')
            if not rec.assignee_id:
                raise UserError(
                    'Yêu cầu chưa có nhân viên phụ trách để đổi.')

        for rec in self:
            reason = rec.reassignment_reason.strip()
            previous_assignee = rec.assignee_id
            new_assignee = rec.reassignment_assignee_id
            rec._write_workflow({
                'assignee_id': rec.reassignment_assignee_id.id,
                'reassignment_assignee_id': False,
                'state': 'assigned',
                'assigned_at': fields.Datetime.now(),
                'started_at': False,
                'escalation_status': 'not_requested',
            })
            rec.env['support.ticket.assignment.log'].sudo().create({
                'ticket_id': rec.id,
                'event': 'reassigned',
                'previous_assignee_id': previous_assignee.id,
                'new_assignee_id': new_assignee.id,
                'user_id': self.env.user.id,
                'reason': reason,
            })
            rec.message_post(
                body='Yêu cầu %s đã được chuyển cho bạn. Lý do: %s' %
                (rec.name, reason),
                partner_ids=[
                    partner_id
                    for partner_id in (
                        new_assignee.partner_id.id,
                        previous_assignee.partner_id.id)
                    if partner_id
                ])

    def action_update_progress(self):
        for rec in self:
            if rec.state != 'in_progress':
                raise UserError('Chỉ có thể cập nhật tiến độ khi đang xử lý.')
            if not rec.progress_note:
                raise UserError('Vui lòng nhập ghi chú cập nhật tiến độ.')
        self._check_assigned_technician()
        for rec in self:
            rec.env['support.ticket.progress'].create({
                'ticket_id': rec.id,
                'progress': rec.progress,
                'note': rec.progress_note,
                'user_id': rec.env.user.id,
            })
        self.message_post(body='Đã cập nhật tiến độ xử lý.')

    def action_request_support(self):
        for rec in self:
            if rec.state != 'problem':
                raise UserError('Chỉ có thể xin hỗ trợ khi đang gặp vấn đề.')
            if not (rec.escalation_reason or '').strip():
                raise UserError('Vui lòng mô tả nội dung cần hỗ trợ nâng cấp.')
            if not rec.escalated_to_id:
                raise UserError('Vui lòng chọn quản lý nhận yêu cầu hỗ trợ.')
            if not rec.escalated_to_id.active or not rec.escalated_to_id.has_group(
                    'library_support.group_support_manager'):
                raise UserError(
                    'Người nhận yêu cầu hỗ trợ phải là quản lý đang hoạt động.')
        self._check_assigned_technician()
        for rec in self:
            reason = rec.escalation_reason.strip()
            rec.write({
                'escalation_reason': reason,
                'escalation_status': 'requested',
            })
            rec.message_post(
                body='Nhân viên kỹ thuật %s đã gửi yêu cầu hỗ trợ cho quản lý %s: %s' % (
                    self.env.user.name,
                    rec.escalated_to_id.name,
                    reason),
                partner_ids=[rec.escalated_to_id.partner_id.id])

    def action_resolve_support(self):
        for rec in self:
            if not self.env.user.has_group(
                    'library_support.group_support_manager'):
                raise UserError('Chỉ quản lý mới được ghi nhận hỗ trợ.')
            if rec.escalation_status != 'requested':
                raise UserError('Yêu cầu này chưa có yêu cầu hỗ trợ đang chờ.')
            if rec.escalated_to_id != self.env.user:
                raise UserError(
                    'Chỉ quản lý được chỉ định mới có thể ghi nhận yêu cầu này.')
            if not (rec.escalation_result or '').strip():
                raise UserError('Vui lòng nhập kết quả hỗ trợ nâng cấp.')
            result = rec.escalation_result.strip()
            rec.write({
                'escalation_result': result,
                'escalation_status': 'resolved',
            })
            rec.message_post(
                body='Quản lý %s đã ghi nhận kết quả hỗ trợ: %s' % (
                    self.env.user.name, result),
                partner_ids=[rec.assignee_id.partner_id.id])


class SupportTicketProgress(models.Model):
    _name = 'support.ticket.progress'
    _description = 'Lịch sử cập nhật tiến độ'
    _order = 'create_date desc'

    ticket_id = fields.Many2one(
        'support.ticket', 'Yêu cầu', required=True, ondelete='cascade')
    progress = fields.Integer('Tiến độ (%)', required=True)
    note = fields.Text('Nội dung cập nhật', required=True)
    user_id = fields.Many2one('res.users', 'Người cập nhật', required=True)


class SupportTicketAssignmentLog(models.Model):
    _name = 'support.ticket.assignment.log'
    _description = 'Lịch sử phân công yêu cầu hỗ trợ'
    _order = 'create_date desc, id desc'

    ticket_id = fields.Many2one(
        'support.ticket', 'Yêu cầu', required=True, ondelete='cascade',
        index=True)
    event = fields.Selection([
        ('assigned', 'Phân công'),
        ('declined', 'Báo chưa sẵn sàng'),
        ('reassigned', 'Đổi người phụ trách'),
    ], 'Thao tác', required=True)
    previous_assignee_id = fields.Many2one(
        'res.users', 'Nhân viên trước')
    new_assignee_id = fields.Many2one(
        'res.users', 'Nhân viên mới')
    user_id = fields.Many2one(
        'res.users', 'Người thực hiện', required=True)
    reason = fields.Text('Lý do')