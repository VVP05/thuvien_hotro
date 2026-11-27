{
    'name': 'Library Support',
    'version': '1.0',
    'summary': 'Quản lý yêu cầu hỗ trợ thiết bị thư viện',
    'category': 'Services',
    'author': 'Nhóm',
    'depends': ['base', 'mail', 'portal'],
    'data': [
    'security/security.xml',
    'data/sequence.xml',
    'data/portal_entry_data.xml',
    'data/catalog_data.xml',
    'views/ticket_views.xml',
    'views/config_views.xml',
    'views/portal_templates.xml',
    'security/ir.access.csv',
],
    'assets': {
        'web.assets_web': [
            'library_support/static/src/js/ticket_report_graph.js',
        ],
    },
    'application': True,
    'license': 'LGPL-3',
}