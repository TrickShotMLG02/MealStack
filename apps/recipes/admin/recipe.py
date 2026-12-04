from django.contrib import admin
from django.forms import HiddenInput
from django.utils.html import format_html, format_html_join
from django.utils.translation import gettext_lazy as _
from nested_admin.nested import NestedModelAdmin, NestedStackedInline, NestedTabularInline

from apps.recipes.models import (
    Recipe,
    RecipeIngredient,
    RecipeStep,
    RecipeNutrition,
    RecipeTag,
    RecipeIngredientGroup,
    RecipeStepGroup,
    RecipeNote,
    RecipeImage,
    Cuisine,
    RecipeComponent,
)
from apps.recipes.services.nutrition import update_recipe_nutrition
from apps.recipes.admin.search import FuzzySearchAdminMixin


class SortableInlineMixin:
    sortable_field_name = None

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        if db_field.name == self.sortable_field_name:
            kwargs["widget"] = HiddenInput()
        return super().formfield_for_dbfield(db_field, request, **kwargs)


class RecipeIngredientInline(SortableInlineMixin, NestedTabularInline):
    model = RecipeIngredient
    fk_name = 'group'
    extra = 0
    autocomplete_fields = ['ingredient', 'unit']
    fields = ['ingredient', 'quantity', 'unit', 'order']
    ordering = ['order']
    sortable_field_name = 'order'

class RecipeIngredientGroupInline(SortableInlineMixin, NestedStackedInline):
    model = RecipeIngredientGroup
    inlines = [RecipeIngredientInline]
    extra = 0
    fields = ['name', 'order']
    ordering = ['order']
    sortable_field_name = 'order'

class RecipeStepInline(SortableInlineMixin, NestedTabularInline):
    model = RecipeStep
    extra = 0
    fields = ['order', 'description']
    ordering = ['order']
    sortable_field_name = 'order'

class RecipeStepGroupInline(SortableInlineMixin, NestedStackedInline):
    model = RecipeStepGroup
    inlines = [RecipeStepInline]
    extra = 0
    fields = ['name', 'order']
    ordering = ['order']
    sortable_field_name = 'order'

class RecipeNutritionInline(NestedTabularInline):
    model = RecipeNutrition
    can_delete = False
    readonly_fields = [
        'total_kcal', 'total_protein', 'total_fat', 'total_carbs', 'total_saturates', 'total_sugar', 'total_salt',
        'per_serving_kcal', 'per_serving_protein', 'per_serving_fat', 'per_serving_carbs', 'per_serving_saturates', 'per_serving_sugar', 'per_serving_salt'
    ]
    max_num = 1
    extra = 0
    verbose_name_plural = _("Nutrition")
    classes = ("collapse",)


class RecipeComponentInline(SortableInlineMixin, NestedTabularInline):
    model = RecipeComponent
    fk_name = "parent_recipe"
    extra = 1
    autocomplete_fields = ["child_recipe"]
    fields = ["child_recipe", "servings", "title_override", "order"]
    ordering = ["order", "id"]
    classes = ("collapse",)
    sortable_field_name = 'order'

class RecipeTagsInline(NestedTabularInline):
    model = RecipeTag
    extra = 1
    classes = ("collapse",)

class RecipeNotesInline(SortableInlineMixin, NestedTabularInline):
    model = RecipeNote
    extra = 1
    classes = ("collapse",)
    sortable_field_name = 'ordering'

class RecipeImageInline(SortableInlineMixin, NestedTabularInline):
    model = RecipeImage
    extra = 0
    ordering = ["ordering", "id"]
    readonly_fields = ("preview",)
    classes = ("collapse",)

    fields = ("preview", "image", "caption", "is_primary", "ordering")
    sortable_field_name = 'ordering'

    def preview(self, obj):
        if not obj.image:
            return "-"
        return format_html(
            '<img src="{}" style="height: 100px; object-fit: contain;" />',
            obj.image.url,
        )

@admin.register(Recipe)
class RecipeAdmin(FuzzySearchAdminMixin, NestedModelAdmin):
    save_on_top = True
    autocomplete_fields = ["cuisine"]
    actions = ["mark_as_published", "mark_as_draft"]
    list_display = [
        'title',
        'primary_image_preview',
        'servings',
        'visibility',
        'preparation_time',
        'cooking_time',
        'resting_time',
        'total_time_display',
        'author',
        'created_at',
        'updated_at',
        'status',
    ]
    list_filter = ['status', 'visibility', 'created_at', 'cuisine']
    search_fields = ['title', 'source', 'author']
    fuzzy_search_fields = search_fields
    fieldsets = (
        (
            _("Recipe"),
            {
                "fields": (
                    "title",
                    "slug",
                    "status",
                    "visibility",
                    "servings",
                    "cuisine",
                    "author",
                    "source",
                    "component_usage_notice",
                ),
            },
        ),
        (
            _("Timing"),
            {
                "fields": (
                    ("preparation_time", "cooking_time", "resting_time"),
                ),
            },
        ),
    )
    readonly_fields = ["component_usage_notice"]

    def primary_image_preview(self, obj):
        """
        Returns the primary image for this recipe, or '-' if none.
        """
        # 'images' is the related_name on RecipeImage.foreignkey
        primary_image = obj.recipeimage_set.filter(is_primary=True).first()
        if primary_image and primary_image.image:
            return format_html(
                '<img src="{}" style="height:50px; object-fit:contain;" />',
                primary_image.image.url
            )
        return "-"

    def component_usage_notice(self, obj):
        if not obj or not obj.pk:
            return _("Save this recipe first to see where it is used.")

        parents = list(
            obj.used_in_recipes.select_related("parent_recipe")
            .order_by("parent_recipe__title")
            .values_list("parent_recipe__title", flat=True)
        )
        if not parents:
            return _("This recipe is not currently linked to another recipe.")

        message = _(
            "This recipe is used by %(count)d other recipe(s). Changes to its ingredients, steps, and nutrition will affect them."
        ) % {"count": len(parents)}
        items = format_html_join("", "<li>{}</li>", ((title,) for title in parents))
        return format_html("<p>{}</p><ul>{}</ul>", message, items)

    component_usage_notice.short_description = _("Linked recipe impact")

    primary_image_preview.short_description = _("Primary Image")

    inlines = [
        RecipeImageInline,
        RecipeIngredientGroupInline,
        RecipeStepGroupInline,
        RecipeComponentInline,
        RecipeNotesInline,
        RecipeNutritionInline,
        RecipeTagsInline,
    ]

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        update_recipe_nutrition(form.instance)

    @admin.action(description=_("Mark selected recipes as published"))
    def mark_as_published(self, request, queryset):
        updated = queryset.update(status="published")
        self.message_user(request, _("Published %(count)d recipe(s).") % {"count": updated})

    @admin.action(description=_("Mark selected recipes as draft"))
    def mark_as_draft(self, request, queryset):
        updated = queryset.update(status="draft")
        self.message_user(request, _("Moved %(count)d recipe(s) to draft.") % {"count": updated})
