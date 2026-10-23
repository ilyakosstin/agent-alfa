namespace $ {

	$mol_test( {

		'ref to mock article opens data browser'() {
			$mol_assert_equal( $bog_agentalfa_panel_ref_arg( 'article:12#c3' )?.item, '12' )
			$mol_assert_equal( $bog_agentalfa_panel_ref_arg( 'article:12' )?.src, null )
		},

		'ref to news_parser article keeps api source'() {
			$mol_assert_equal( $bog_agentalfa_panel_ref_arg( 'article:837', 'api' )?.src, 'api' )
		},

		'refs to web, alfa and company'() {
			$mol_assert_equal( $bog_agentalfa_panel_ref_arg( 'web:yuan-shock-blog' )?.tab, 'web' )
			$mol_assert_equal( $bog_agentalfa_panel_ref_arg( 'alfa:ALFA-KS#p02' )?.item, 'ALFA-KS' )
			$mol_assert_equal( $bog_agentalfa_panel_ref_arg( 'company:U_5658:facts' )?.company, 'U_5658' )
			$mol_assert_equal( $bog_agentalfa_panel_ref_arg( 'calc:1' ), null )
		},

		'claims text keeps quotes'() {
			$mol_assert_equal(
				$bog_agentalfa_panel_claims_text( [ { text: 'Ставка 14%', origin: 'news_fact', refs: [], quote: 'сохранил 14%' } ] ),
				'- Ставка 14% («сохранил 14%»)',
			)
		},

		'date and clip'() {
			$mol_assert_equal( $bog_agentalfa_panel_date( '2026-10-20T09:00:00+03:00' ), '2026-10-20 09:00' )
			$mol_assert_equal( $bog_agentalfa_panel_date( null ), '—' )
			$mol_assert_equal( $bog_agentalfa_panel_clip( 'абвгд', 3 ), 'абв…' )
		},

	} )

}
