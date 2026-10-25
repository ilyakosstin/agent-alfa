namespace $.$$ {

	const claim = ( text: string ) => ({ text, origin: 'news_fact' as const, refs: [], quote: null, reasoning: null })

	const insight = ( patch: object = {} ) => ({
		sources: [], title: 'Новость', importance: 0.5, importance_breakdown: {}, basis: [],
		what_happened: [ claim( 'a' ) ], consequences: [ claim( 'b' ) ], why_it_matters: [ claim( 'c' ) ],
		bank_view: [], no_bank_view: true, actions: [ 'действие' ],
		... patch,
	})

	$mol_test({

		'empty sections are not rendered'( $ ) {
			const view = $bog_agentalfa_alfa_web_insight.make({
				$, insight: ()=> insight({ actions: [], why_it_matters: [], what_happened: [] }),
			})
			const rows = view.rows()
			$mol_assert_not( rows.includes( view.Actions() ) )
			$mol_assert_not( rows.includes( view.Actions_title() ) )
			$mol_assert_not( rows.includes( view.Why() ) )
			$mol_assert_not( rows.includes( view.Happened() ) )
			$mol_assert_not( rows.includes( view.Happened_title() ) )
			$mol_assert_ok( rows.includes( view.Consequences() ) )
		},

		'filled sections are rendered and bank section is gone'( $ ) {
			const view = $bog_agentalfa_alfa_web_insight.make({ $, insight: ()=> insight() })
			const rows = view.rows()
			for( const part of [ view.Happened(), view.Consequences(), view.Actions(), view.Why() ] ) {
				$mol_assert_ok( rows.includes( part ) )
			}
			$mol_assert_equal( ( view as any ).Bank, undefined )
		},

		'ask context carries no separate bank position'( $ ) {
			const view = $bog_agentalfa_alfa_web_insight.make({ $, insight: ()=> insight() })
			$mol_assert_not( view.context().includes( 'Позиция банка' ) )
		},

	})
}
