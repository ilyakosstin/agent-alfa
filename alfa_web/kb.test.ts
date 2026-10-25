namespace $.$$ {
	$mol_test({

		'quote is marked inside paragraph ignoring spacing and case'( $ ) {
			const para = $bog_agentalfa_alfa_web_kb_para.make({
				$,
				text: ()=> 'Банк ожидает  паузы по ставке до конца года.',
				quote: ()=> 'ожидает паузы ПО ставке',
			})
			$mol_assert_equal( para.mark_text(), 'ожидает  паузы по ставке' )
			$mol_assert_equal( para.parts().length, 3 )
			$mol_assert_equal( para.parts()[ 0 ], 'Банк ' )
			$mol_assert_equal( para.parts()[ 2 ], ' до конца года.' )
		},

		'paragraph without quote or with unknown quote stays whole'( $ ) {
			const text = 'Банк ожидает паузы.'
			$mol_assert_like( $bog_agentalfa_alfa_web_kb_para.make({ $, text: ()=> text }).parts(), [ text ] )
			$mol_assert_like( $bog_agentalfa_alfa_web_kb_para.make({ $, text: ()=> text, quote: ()=> 'другое' }).parts(), [ text ] )
		},

		'regexp symbols in quote are matched literally'( $ ) {
			const para = $bog_agentalfa_alfa_web_kb_para.make({ $, text: ()=> 'Ставка (14,0%) сохранена.', quote: ()=> '(14,0%)' })
			$mol_assert_equal( para.mark_text(), '(14,0%)' )
		},

		'kb link carries document, paragraph and quote'( $ ) {
			const arg = $bog_agentalfa_alfa_web_kb_arg( 'alfa:DOC-1#p07', 'цитата' )
			$mol_assert_equal( arg.section, 'kb' )
			$mol_assert_equal( arg.kbdoc, 'DOC-1' )
			$mol_assert_equal( arg.kbpara, 'p07' )
			$mol_assert_equal( arg.kbq, 'цитата' )
			$mol_assert_equal( $bog_agentalfa_alfa_web_kb_arg( 'alfa:DOC-1' ).kbpara, null )
		},

		'only the paragraph from the link is highlighted'( $ ) {
			$.$mol_state_arg.dict({ kbdoc: 'DOC-1', kbpara: 'p02', kbq: 'x' })
			const doc = $bog_agentalfa_alfa_web_kb.make({ $ }).Doc()
			$mol_assert_ok( doc.para_hit( 'p02' ) )
			$mol_assert_not( doc.para_hit( 'p01' ) )
			$.$mol_state_arg.dict({})
		},

	})
}
