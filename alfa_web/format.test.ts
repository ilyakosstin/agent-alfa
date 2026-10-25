namespace $ {

	$mol_test( {

		'ref to article opens data browser on real news by default'() {
			$mol_assert_equal( $bog_agentalfa_alfa_web_ref_arg( 'article:12#c3' )?.item, '12' )
			$mol_assert_equal( $bog_agentalfa_alfa_web_ref_arg( 'article:12' )?.src, null )
		},

		'ref to mock article keeps mock source'() {
			$mol_assert_equal( $bog_agentalfa_alfa_web_ref_arg( 'article:837', 'mock' )?.src, 'mock' )
		},

		'refs to web, alfa and company'() {
			$mol_assert_equal( $bog_agentalfa_alfa_web_ref_arg( 'web:yuan-shock-blog' )?.tab, 'web' )
			$mol_assert_like( $bog_agentalfa_alfa_web_ref_arg( 'alfa:ALFA-KS#p02' ), $bog_agentalfa_alfa_web_kb_arg( 'alfa:ALFA-KS#p02' ) )
			$mol_assert_equal( $bog_agentalfa_alfa_web_kb_arg( 'alfa:ALFA-KS#p02', 'цитата' ).kbq, 'цитата' )
			$mol_assert_equal( $bog_agentalfa_alfa_web_kb_arg( 'alfa:ALFA-KS#p02' ).section, 'kb' )
			$mol_assert_equal( $bog_agentalfa_alfa_web_ref_arg( 'company:U_5658:facts' )?.company, 'U_5658' )
			$mol_assert_equal( $bog_agentalfa_alfa_web_ref_arg( 'calc:1' ), null )
		},

		'claims text keeps quotes'() {
			$mol_assert_equal(
				$bog_agentalfa_alfa_web_claims_text( [ { text: 'Ставка 14%', origin: 'news_fact', refs: [], quote: 'сохранил 14%' } ] ),
				'- Ставка 14% («сохранил 14%»)',
			)
		},

		'date and clip'() {
			$mol_assert_equal( $bog_agentalfa_alfa_web_date( '2026-10-20T09:00:00+03:00' ), '2026-10-20 09:00' )
			$mol_assert_equal( $bog_agentalfa_alfa_web_date( null ), '—' )
			$mol_assert_equal( $bog_agentalfa_alfa_web_clip( 'абвгд', 3 ), 'абв…' )
		},

	} )

}
