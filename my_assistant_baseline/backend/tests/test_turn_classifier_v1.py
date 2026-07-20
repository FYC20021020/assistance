from backend.app.control.turn_classifier import TurnClassifier


def test_turn_classifier_builds_analysis_contract_for_architecture_question():
    classifier = TurnClassifier()
    contract = classifier.build_contract('请详细分析当前架构并给出语音链路修改方案')

    assert contract.response_mode == 'analysis'
    assert contract.should_be_structured is True
    assert contract.reasoning_tier == 'strong_local'
    assert contract.persona_scope == 'task_wrap_only'
    assert contract.carryover_mode == 'task_only'
    assert '当前架构' in contract.task_contract
    assert '语音链路' in contract.task_contract


def test_turn_classifier_marks_project_terms_for_glossary():
    classifier = TurnClassifier()
    contract = classifier.build_contract('结合 transcript 和 session state 看一下当前 router 的问题')
    assert contract.should_use_glossary is True


def test_turn_classifier_marks_grounding_required_for_system_explain():
    classifier = TurnClassifier()
    contract = classifier.build_contract('你帮我解释一下现在的文件架构吧，按 backend/app 讲')
    assert contract.response_mode == 'system_explain'
    assert contract.grounding_required is True
    assert contract.reasoning_tier == 'strong_local'
