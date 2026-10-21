namespace $.$$ {

	$mol_style_define( $bog_agentalfa_dashboard_article, {
		flex: { basis: '50rem' },
		Body_content: {
			flex: { direction: 'column' },
			padding: $mol_gap.block,
			gap: $mol_gap.block,
		},
		Reason: {
			padding: $mol_gap.block,
			background: { color: '#ff980033' },
			border: { radius: $mol_gap.round },
		},
		Meta: {
			flex: { wrap: 'wrap' },
			gap: $mol_gap.space,
		},
		Meta_item: {
			flex: { basis: '11rem', grow: 1 },
		},
		Tag_group: {
			flex: { direction: 'row', wrap: 'wrap' },
			alignItems: 'center',
			gap: $mol_gap.space,
		},
		Tag: {
			padding: { top: '0.125rem', bottom: '0.125rem', left: '0.5rem', right: '0.5rem' },
			background: { color: $mol_theme.card },
			border: { radius: $mol_gap.round },
		},
		Summary: {
			padding: $mol_gap.text,
		},
		Claims: {
			padding: $mol_gap.text,
			color: $mol_theme.shade,
		},
		Entities: {
			padding: $mol_gap.text,
		},
		Text: {
			display: 'block',
			whiteSpace: 'pre-wrap',
			padding: $mol_gap.text,
			lineHeight: '1.6',
		},
		Segment: {
			display: 'inline',
		},
		Chunk_text: {
			display: 'block',
			whiteSpace: 'pre-wrap',
			padding: $mol_gap.text,
		},
	} )

}
