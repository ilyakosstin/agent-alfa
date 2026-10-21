namespace $.$$ {

	$mol_style_define( $bog_agentalfa_dashboard_dist, {
		flex: { grow: 1, basis: '20rem' },
		Row: {
			alignItems: 'center',
			gap: $mol_gap.space,
			padding: { top: '0.125rem', bottom: '0.125rem' },
		},
		Row_label: {
			flex: { basis: '45%', shrink: 0 },
			overflow: { x: 'hidden' },
			textOverflow: 'ellipsis',
			whiteSpace: 'nowrap',
		},
		Row_portion: {
			flex: { grow: 1 },
		},
		Row_count: {
			flex: { basis: '3rem', shrink: 0 },
			justifyContent: 'flex-end',
		},
	} )

}
