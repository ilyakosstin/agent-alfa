namespace $ {

	const bank_claim = {
		text: 'Спрос может упасть',
		origin: 'model_inference' as const,
		refs: [ 'alfa:DOC-1#p07' ],
		quote: null,
		reasoning: 'Ставка не снизится, спрос на кредиты слабый',
		bank_facts: [ { text: 'Банк ждёт паузы по ставке', ref: 'alfa:DOC-1#p07', quote: 'Мы ожидаем паузу.' } ],
	}

	$mol_test({

		'inference with bank fact lists alfa bank among sources'( $ ) {
			const claim = $bog_agentalfa_alfa_web_claim.make({ $, claim: ()=> bank_claim })
			$mol_assert_equal( claim.origin(), 'Источник: AI, Альфа-Банк' )
			const plain = $bog_agentalfa_alfa_web_claim.make({ $, claim: ()=> ({ ... bank_claim, bank_facts: [] }) })
			$mol_assert_equal( plain.origin(), 'Источник: AI' )
		},

		'bank fact leads to the knowledge base quote'( $ ) {
			const claim = $bog_agentalfa_alfa_web_claim.make({ $, claim: ()=> bank_claim })
			$mol_assert_like( claim.bank_fact_arg( 0 ), $bog_agentalfa_alfa_web_kb_arg( 'alfa:DOC-1#p07', 'Мы ожидаем паузу.' ) )
			$mol_assert_equal( claim.bank_fact_text( 0 ), 'Банк ждёт паузы по ставке' )
		},

		'expanded claim shows reasoning without label and no plain refs'( $ ) {
			const claim = $bog_agentalfa_alfa_web_claim.make({ $, claim: ()=> bank_claim })
			$mol_assert_like( claim.rows(), [ claim.Head() ] )
			claim.expanded( true )
			$mol_assert_like( claim.body(), [ claim.Origin(), claim.Reasoning(), claim.Bank_facts() ] )
			$mol_assert_equal( claim.reasoning(), 'Ставка не снизится, спрос на кредиты слабый' )
		},

		'claim without reasoning and facts shows only origin and quote'( $ ) {
			const claim = $bog_agentalfa_alfa_web_claim.make({
				$, claim: ()=> ({ text: 'x', origin: 'news_fact', refs: [ 'article:1#chunk:0' ], quote: 'Цитата.', reasoning: null }),
			})
			claim.expanded( true )
			$mol_assert_like( claim.body(), [ claim.Origin(), claim.Quote() ] )
		},

	})
}
