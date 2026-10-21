namespace $.$$ {

	$mol_style_define( $bog_agentalfa_dashboard_sources, {
		flex: { basis: '60rem' },
		Summary: {
			color: $mol_theme.shade,
			alignItems: 'center',
		},
		Table: {
			padding: $mol_gap.block,
		},
		Head: {
			display: 'grid',
			gridTemplateColumns: '2fr 1fr 1fr 1fr 2fr 4rem',
			gap: $mol_gap.space,
			padding: $mol_gap.text,
			font: { weight: 'bold' },
		},
		Row: {
			display: 'grid',
			gridTemplateColumns: '2fr 1fr 1fr 1fr 2fr 4rem',
			gap: $mol_gap.space,
			padding: $mol_gap.text,
			border: { radius: $mol_gap.round },
			'@': {
				bog_agentalfa_dashboard_sources_stale: {
					true: {
						background: { color: '#f4433626' },
					},
				},
			},
		},
		Error: {
			color: $mol_theme.special,
			overflowWrap: 'anywhere',
		},
		Count: {
			justifyContent: 'flex-end',
		},
	} )

}
