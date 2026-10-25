namespace $ {

	$mol_test({

		'integers get non-breaking thousand separators'() {
			$mol_assert_equal( $bog_agentalfa_alfa_web_parser_format_int( 0 ), '0' )
			$mol_assert_equal( $bog_agentalfa_alfa_web_parser_format_int( 1234 ), '1 234' )
			$mol_assert_equal( $bog_agentalfa_alfa_web_parser_format_int( -1234567 ), '−1 234 567' )
			$mol_assert_equal( $bog_agentalfa_alfa_web_parser_format_int( null ), '—' )
			$mol_assert_equal( $bog_agentalfa_alfa_web_parser_format_int( NaN ), '—' )
		},

		'rubles keep two decimals'() {
			$mol_assert_equal( $bog_agentalfa_alfa_web_parser_format_rub( 35.2 ), '35,20 ₽' )
			$mol_assert_equal( $bog_agentalfa_alfa_web_parser_format_rub( 1200.005 ), '1 200,01 ₽' )
			$mol_assert_equal( $bog_agentalfa_alfa_web_parser_format_rub( 0 ), '0,00 ₽' )
			$mol_assert_equal( $bog_agentalfa_alfa_web_parser_format_rub( undefined ), '—' )
		},

		'percent and score'() {
			$mol_assert_equal( $bog_agentalfa_alfa_web_parser_format_percent( 0.854 ), '85%' )
			$mol_assert_equal( $bog_agentalfa_alfa_web_parser_format_score( 0.8 ), '0.80' )
			$mol_assert_equal( $bog_agentalfa_alfa_web_parser_format_score( null ), '—' )
		},

		'datetime in given offset'() {
			$mol_assert_equal( $bog_agentalfa_alfa_web_parser_format_datetime( '2026-10-21T18:05:01Z', 0 ), '21.10.2026 18:05' )
			$mol_assert_equal( $bog_agentalfa_alfa_web_parser_format_datetime( '2026-10-21T22:30:00Z', 180 ), '22.10.2026 01:30' )
			$mol_assert_equal( $bog_agentalfa_alfa_web_parser_format_datetime( null ), '—' )
			$mol_assert_equal( $bog_agentalfa_alfa_web_parser_format_datetime( 'garbage' ), 'garbage' )
		},

		'relative time'() {
			const now = Date.parse( '2026-10-21T18:00:00Z' )
			$mol_assert_equal( $bog_agentalfa_alfa_web_parser_format_ago( '2026-10-21T17:59:30Z', now ), 'только что' )
			$mol_assert_equal( $bog_agentalfa_alfa_web_parser_format_ago( '2026-10-21T17:15:00Z', now ), '45 мин назад' )
			$mol_assert_equal( $bog_agentalfa_alfa_web_parser_format_ago( '2026-10-21T12:00:00Z', now ), '6 ч назад' )
			$mol_assert_equal( $bog_agentalfa_alfa_web_parser_format_ago( '2026-10-18T18:00:00Z', now ), '3 д назад' )
			$mol_assert_equal( $bog_agentalfa_alfa_web_parser_format_ago( null, now ), 'никогда' )
		},

		'status tone follows kit status colors'() {
			$mol_assert_equal( $bog_agentalfa_alfa_web_parser_status_tone( 'body_done' ), 'positive' )
			$mol_assert_equal( $bog_agentalfa_alfa_web_parser_status_tone( 'failed_header' ), 'negative' )
			$mol_assert_equal( $bog_agentalfa_alfa_web_parser_status_tone( 'duplicate_url' ), 'attention' )
			$mol_assert_equal( $bog_agentalfa_alfa_web_parser_status_tone( 'filtered_out' ), 'neutral' )
			$mol_assert_equal( $bog_agentalfa_alfa_web_parser_status_tone( 'header_done' ), 'info' )
		},

		'status color is a css variable with fallback'() {
			$mol_assert_equal( $bog_agentalfa_alfa_web_parser_status_color( 'body_done' ), 'var(--bog_agentalfa_alfa_web_status_body_done, var(--mol_theme_shade))' )
			$mol_assert_equal( $bog_agentalfa_alfa_web_parser_status_color( 'x;y' ), 'var(--bog_agentalfa_alfa_web_status_unknown, var(--mol_theme_shade))' )
		},

		'day label'() {
			$mol_assert_equal( $bog_agentalfa_alfa_web_parser_format_day( '2026-10-21' ), '21.10' )
		},

		'query skips empty values and encodes the rest'() {
			$mol_assert_equal( $bog_agentalfa_alfa_web_parser_query( {} ), '' )
			$mol_assert_equal(
				$bog_agentalfa_alfa_web_parser_query( { status: 'body_done', source: '', q: 'ставка ЦБ', min_relevance: NaN, page: 2, to: undefined, from: null } ),
				'?status=body_done&q=%D1%81%D1%82%D0%B0%D0%B2%D0%BA%D0%B0%20%D0%A6%D0%91&page=2',
			)
			$mol_assert_equal( $bog_agentalfa_alfa_web_parser_query( { min_relevance: 0 } ), '?min_relevance=0' )
		},

		'taxonomy label is the head of description'() {
			$mol_assert_equal( $bog_agentalfa_alfa_web_parser_taxonomy_label( 'Решения и сигналы ЦБ — ключевая ставка.' ), 'Решения и сигналы ЦБ' )
			$mol_assert_equal( $bog_agentalfa_alfa_web_parser_taxonomy_label( 'Строительство (здания, инфраструктура)' ), 'Строительство' )
			$mol_assert_equal( $bog_agentalfa_alfa_web_parser_taxonomy_label( 'Бюджет, госрасходы, госзаказ.' ), 'Бюджет, госрасходы, госзаказ' )
			$mol_assert_equal( $bog_agentalfa_alfa_web_parser_taxonomy_label( 'а'.repeat( 60 ), 10 ), 'ааааааааа…' )
			$mol_assert_equal( $bog_agentalfa_alfa_web_parser_taxonomy_label( undefined ), '' )
		},

	})

}
