from rest_framework import serializers


class EmergingOpportunitySerializer(serializers.Serializer):
    id = serializers.IntegerField()
    title = serializers.CharField()
    workflow_id = serializers.IntegerField()
    workflow_name = serializers.CharField()
    business_unit = serializers.CharField()


class EmergingShapeGroupSerializer(serializers.Serializer):
    ai_role = serializers.CharField()
    human_in_loop_required = serializers.BooleanField()
    business_unit_count = serializers.IntegerField()
    business_units = serializers.ListField(child=serializers.CharField())
    opportunity_count = serializers.IntegerField()
    opportunities = EmergingOpportunitySerializer(many=True)
    is_emerging = serializers.BooleanField()
    note = serializers.CharField()
    matched_patterns = serializers.ListField(child=serializers.CharField())
