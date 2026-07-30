{
    'name': 'Padrón ARCA A13',
    'version': '19.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'Actualiza los datos del contacto desde el padrón de ARCA (WS A13)',
    'author': 'Yagüven C.G.',
    'license': 'AGPL-3',
    # Por qué solo l10n_ar_edi: el WSAA (token/sign, firma PKCS#7 del certificado)
    # y el cliente zeep ya son nativos de Enterprise. No usamos pyafipws ni OCA.
    'depends': [
        'l10n_ar_edi',
    ],
    'data': [
        'views/res_partner_views.xml',
    ],
    'installable': True,
    'application': False,
}
