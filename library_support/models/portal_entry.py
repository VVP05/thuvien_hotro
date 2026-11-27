from odoo import models


class SupportPortalEntry(models.Model):
    _inherit = 'portal.entry'

    def _filter_visible_portal_cards(self):
        entries = super()._filter_visible_portal_cards()
        support_entry = self.env.ref(
            'library_support.portal_entry_support_requests',
            raise_if_not_found=False)
        if (
            support_entry
            and not self.env.user.has_group(
                'base.group_portal')
        ):
            entries -= support_entry
        return entries
